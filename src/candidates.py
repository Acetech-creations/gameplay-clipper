def merge_candidates(items, duration, min_sec=18, max_sec=52, limit=16, pad=1.5):
    spans=[]
    for a,b,*_ in sorted(items):
        a=max(0,float(a)-pad); b=min(duration,float(b)+pad)
        if b<=a: continue
        if spans and a<=spans[-1][1]+1: spans[-1][1]=max(spans[-1][1],b)
        else: spans.append([a,b])
    out=[]
    for a,b in spans:
        while b-a>max_sec:
            out.append([a,a+max_sec]); a+=max_sec
        if b-a>=min_sec: out.append([a,b])
        elif out and a-out[-1][0]<max_sec: out[-1][1]=min(max_sec+out[-1][0],b)
    return sorted(out,key=lambda x:x[1]-x[0],reverse=True)[:limit]

def detect_audio_candidates(path,duration):
    # Silence intervals provide rough activity windows; scoring refines them.
    import subprocess,re
    # Audio-only scan: without -vn FFmpeg also decodes every video frame, which
    # made long phone/game recordings appear stuck before candidate discovery.
    p=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-vn','-i',str(path),'-af','silencedetect=noise=-32dB:d=0.35','-f','null','-'],capture_output=True,text=True)
    sil=[(float(a),float(b)) for a,b in re.findall(r'silence_start: ([\d.]+).*?silence_end: ([\d.]+)',p.stderr,re.S)]
    active=[]; cur=0
    for a,b in sil:
        if a-cur>2: active.append((cur,a))
        cur=b
    if duration-cur>2: active.append((cur,duration))
    return merge_candidates(active,duration)

def cluster_fight_events(events,duration,pre_roll=10,post_roll=15,merge_gap=5):
    """Build intervals from killfeed events and compact firing bursts."""
    spans=[]
    shots=sorted(t for t,kind,_ in events if kind=='shot')
    kills=sorted(t for t,kind,_ in events if kind=='hud')
    # A killfeed flash anchors a real engagement. Group eliminations during a
    # multi-enemy fight, retaining approach and the post-fight result screen.
    groups=[]; current=[]
    for t in kills:
        # A long gap between killfeed flashes is likely a new engagement;
        # the old 25-second gap chained kills across entire matches.
        if current and t-current[-1]>10: groups.append(current); current=[]
        current.append(t)
    if current: groups.append(current)
    for group in groups:
        spans.append([max(0,group[0]-pre_roll),min(duration,group[-1]+post_roll)])
    # Gunfire can identify a fight even without a kill. Require a tight burst
    # so vehicle engines and scattered impacts do not become whole-match clips.
    groups=[]; current=[]
    for t in shots:
        if current and t-current[-1]>1.5: groups.append(current); current=[]
        current.append(t)
    if current: groups.append(current)
    for group in groups:
        if len(group)<8: continue
        # Audio bursts need only a short tail; killfeed anchored spans above
        # keep the longer payoff/result-screen tail.
        a=max(0,group[0]-pre_roll); b=min(duration,group[-1]+8)
        if not any(a<=k+20 and b>=k-15 for k in kills): spans.append([a,b])
    spans.sort(); merged=[]
    for a,b in spans:
        if merged and a<=merged[-1][1]+merge_gap: merged[-1][1]=max(merged[-1][1],b)
        else: merged.append([a,b])
    return merged

def detect_peak_candidates(path,duration,min_sec=18,max_sec=52,limit=16,progress=None):
    """Find energetic windows from low-resolution motion and audio loudness.

    Samples video at one frame every two seconds and audio at 8 kHz. This keeps
    analysis much lighter than decoding a full-resolution copy and works without
    OpenCV or cloud services.
    """
    import subprocess,math
    if duration<=0: return []
    frame_bytes=160*90*3
    # Decode only a small grayscale stream and pipe frames directly to memory.
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-skip_frame','nokey','-i',str(path),'-an','-vf','fps=2,scale=160:90:flags=fast_bilinear,format=rgb24','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    motion=[]; combat=[]; kill_changes=[]; prev=None; k=0
    while True:
        frame=proc.stdout.read(frame_bytes)
        if len(frame)!=frame_bytes: break
        if prev is None: motion.append(0.0)
        else: motion.append(sum(abs(a-b) for a,b in zip(frame,prev))/(frame_bytes*255))
        # Red enemy indicators and localized killfeed/ammo HUD changes are
        # useful cues; avoid the minimap at top-left, which changes during travel.
        red=0; total=0; hud_delta=0; kill_delta=0
        for y in range(7,45):
            base=y*160*3
            for x in range(40,159):
                j=base+x*3; r,g,b=frame[j],frame[j+1],frame[j+2]; total+=1
                if r>150 and g<115 and b<105 and r>g*1.45: red+=1
                if prev is not None and x>=110: hud_delta+=abs(r-prev[j])+abs(g-prev[j+1])+abs(b-prev[j+2])
        if prev is not None:
            # CODM places the kill feed directly below the minimap on the left.
            # The old code sampled the minimap itself, mistaking travel for kills.
            for y in range(26,45):
                for x in range(0,36):
                    j=(y*160+x)*3
                    kill_delta+=abs(frame[j]-prev[j])+abs(frame[j+1]-prev[j+1])+abs(frame[j+2]-prev[j+2])
        # Right-side killfeed and weapon HUD change near combat; sample every
        # half second so short hit/kill flashes are less likely to disappear.
        combat.append(red/max(1,total)+(hud_delta/max(1,38*49*3*255))*.5)
        kill_changes.append(kill_delta/max(1,19*36*3*255))
        prev=frame; k+=1
        if progress and k%120==0: progress(min(duration,k*.5),duration,'motion')
    proc.stdout.close(); rc=proc.wait()
    if rc and not motion: raise RuntimeError('FFmpeg could not decode frames for motion scoring')
    # Half-second RMS audio envelopes preserve short gunfire and impact bursts.
    audio_cmd=['ffmpeg','-hide_banner','-loglevel','error','-i',str(path),'-vn','-ac','1','-ar','8000','-f','s16le','pipe:1']
    audio_proc=subprocess.Popen(audio_cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    from array import array
    audio=[]; gunfire=[]; chunk=400
    while True:
        raw=audio_proc.stdout.read(chunk*2)
        if not raw: break
        if len(raw)%2: raw=raw[:-1]
        vals=array('h'); vals.frombytes(raw)
        if vals:
            energy=sum(v*v for v in vals)/len(vals); rms=math.sqrt(energy)/32768; peak=max(abs(v) for v in vals)/32768
            hp=math.sqrt(sum((vals[j]-vals[j-1])**2 for j in range(1,len(vals)))/max(1,len(vals)-1))/65536
            high_ratio=hp/(rms+.0001)
            # Keep softer, less explosive weapon sounds too. A transient must
            # still stand above its local RMS and contain high-frequency energy
            # so ambience and steady engine noise do not dominate.
            audio.append(rms); gunfire.append(max(0,peak-rms)*min(2,high_ratio) if peak>.055 and peak/(rms+.0001)>1.35 and high_ratio>.14 else 0)
    audio_proc.stdout.close(); audio_proc.wait()
    # Longer windows preserve a full engagement when a rapid opening burst
    # starts before the strongest audio or killfeed cue.
    clip_len=min(max_sec,max(min_sec,32.0),duration)
    if clip_len<min_sec: return []
    step=4.0; windows=[]; t=0.0
    while t+clip_len<=duration+1e-6:
        lo=max(0,int(t*2)); hi=min(len(motion),int(math.ceil((t+clip_len)*2)))
        mv=sorted(motion[lo:hi]); tail=mv[int(len(mv)*.65):] or mv
        # Tail mean emphasizes bursts over static menus or loading screens.
        motion_score=(sum(tail)/len(tail) if tail else 0)*.7+(sum(mv)/len(mv) if mv else 0)*.3
        alo=max(0,int(t/.05)); ahi=min(len(audio),int(math.ceil((t+clip_len)/.05)))
        av=audio[alo:ahi]
        if av:
            av_sorted=sorted(av); loud=av_sorted[int(len(av_sorted)*.9):]
            flux=sorted(abs(av[i]-av[i-1]) for i in range(1,len(av)))
            bursts=flux[int(len(flux)*.9):]
            audio_score=.4*(sum(loud)/max(1,len(loud)))+.6*(sum(bursts)/max(1,len(bursts)))
        else: audio_score=0
        gv=gunfire[alo:ahi]
        # Weight an isolated firing burst most when it lands near the clip's
        # center, leaving enough lead-in and payoff around the shot.
        gunfire_score=sum(v*math.exp(-abs((alo+i)*.05-(t+clip_len/2))/(clip_len*.28)) for i,v in enumerate(gv))
        cv=combat[lo:hi]; combat_score=sum(sorted(cv)[int(len(cv)*.85):])/max(1,len(sorted(cv)[int(len(cv)*.85):])) if cv else 0
        kill_score=sum(kill_changes[lo:hi])
        windows.append({'start':t,'end':t+clip_len,'motion':motion_score,'audio':audio_score,'combat':combat_score,'kills':kill_score,'gunfire':gunfire_score})
        t+=step
    if duration-clip_len>step and (not windows or windows[-1]['start']<duration-clip_len):
        t=duration-clip_len; lo=max(0,int(t*2)); hi=min(len(motion),int(math.ceil(duration*2))); mv=sorted(motion[lo:hi]); tail=mv[int(len(mv)*.65):] or mv
        alo=max(0,int(t/.05)); av=audio[alo:]
        avs=sorted(av); loud=avs[int(len(avs)*.9):] or avs; flux=sorted(abs(av[i]-av[i-1]) for i in range(1,len(av))); bursts=flux[int(len(flux)*.9):] or flux
        cv=combat[lo:hi]; cv=sorted(cv); topc=cv[int(len(cv)*.85):] or cv
        gv=gunfire[alo:]; gunfire_score=sum(v*math.exp(-abs((alo+i)*.05-(t+clip_len/2))/(clip_len*.28)) for i,v in enumerate(gv))
        windows.append({'start':t,'end':duration,'motion':(sum(tail)/len(tail) if tail else 0)*.7+(sum(mv)/len(mv) if mv else 0)*.3,'audio':.4*(sum(loud)/max(1,len(loud)))+.6*(sum(bursts)/max(1,len(bursts))),'combat':sum(topc)/len(topc) if topc else 0,'kills':sum(kill_changes[lo:hi]),'gunfire':gunfire_score})
    if not windows: return []
    mmax=max(w['motion'] for w in windows) or 1; amax=max(w['audio'] for w in windows) or 1; cmax=max(w['combat'] for w in windows) or 1; kmax=max(w['kills'] for w in windows) or 1; gmax=max(w['gunfire'] for w in windows) or 1
    for w in windows: w['score']=.15*w['motion']/mmax+.10*w['audio']/amax+.10*w['combat']/cmax+.15*w['kills']/kmax+.50*w['gunfire']/gmax
    # Include quieter firing-like transients; the previous top-2% floor missed
    # subdued shots and suppressed weapons in otherwise quiet engagements.
    shot_floor=max(.025,sorted(gunfire)[int(len(gunfire)*.97)] if gunfire else .025)
    events=[(i*.05,'shot',v) for i,v in enumerate(gunfire) if v>=shot_floor]
    events.extend((i*.5,'hud',v) for i,v in enumerate(kill_changes) if v>.16)
    fights=cluster_fight_events(events,duration)
    target_count=min(limit,max(1,math.ceil(duration/90)))
    if fights:
        result=[]
        for a,b in fights:
            # A match-long merged burst is a false positive, not one fight.
            if b-a>max_sec*2: continue
            segment_start=a
            while segment_start<b:
                segment_end=min(b,segment_start+max_sec)
                if segment_end-segment_start<min_sec: break
                overlap=[w for w in windows if w['start']<segment_end and w['end']>segment_start]
                signals={k:max((w.get(k,0) for w in overlap),default=0) for k in ('motion','audio','combat','kills','gunfire')}
                score=sum(w['score'] for w in overlap)/max(1,len(overlap))
                result.append({'start':segment_start,'end':segment_end,'score':score,'fight':True,**signals})
                segment_start=segment_end
        # Fight events can be missed when shots are quiet or the killfeed is
        # obscured. Add strong, spread-out activity windows in uncovered parts
        # of the timeline instead of returning only the event clusters found.
        for w in spread_windows(windows,duration,target_count):
            if w.get('score',0)<.22 or not (w.get('gunfire',0)>.015 or w.get('kills',0)>.06): continue
            if any(w['start']<f['end'] and w['end']>f['start'] for f in result): continue
            result.append({**w,'fight':False})
        return sorted(result,key=lambda x:x['start'])
    # Pick the strongest eligible moment in each equal-duration section of the
    # recording. This prevents the compilation from clustering in one fight.
    return spread_windows(windows,duration,target_count)

def spread_windows(windows,duration,limit):
    picked=[]
    span=float(windows[0]['end']-windows[0]['start']) if windows and 'end' in windows[0] else duration/limit
    min_gap=max(span+2,duration/limit*.5)
    for i in range(limit):
        left=duration*i/limit; right=duration*(i+1)/limit
        pool=[w for w in windows if w.get('score',0)>=.2 and left<=w['start']<right and all(abs(w['start']-p['start'])>=min_gap for p in picked)]
        if pool: picked.append(max(pool,key=lambda x:x['score']))
    return picked
