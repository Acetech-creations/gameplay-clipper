import subprocess,math
from fractions import Fraction

def ass_filter_path(path):
    # FFmpeg parses ':' as an option separator even inside Windows drive paths.
    return str(path).replace('\\','/').replace(':',r'\:').replace("'",r"\'")

def pillarbox_crop(iw,ih,game='default'):
    cw=math.floor(ih*.907)
    return cw,max(0,(iw-cw)//2)

def _scale_zones(zones,duration,multiplier,preserve_start=0.0,preserve_end=0.0):
    """Apply a global pace target while retaining the opening and ending beats."""
    result=[]
    for a,b,speed in zones:
        cuts=sorted({a,b,max(a,min(b,preserve_start)),max(a,min(b,duration-preserve_end))})
        for left,right in zip(cuts,cuts[1:]):
            if right<=left: continue
            protected=(left<preserve_start or right>duration-preserve_end)
            value=1.0 if protected else speed*max(1.0,float(multiplier))
            if result and result[-1][1]==left and result[-1][2]==value:
                result[-1]=(result[-1][0],right,value)
            else: result.append((left,right,value))
    return result or [(0.0,duration,max(1.0,float(multiplier)))]

def _pace_zones(source,start,duration,info,enabled=True,speed_multiplier=1.0,preserve_start=0.0,preserve_end=0.0):
    """Find fight-aware zones, then scale them toward the requested reel length."""
    if not enabled or not info.get('audio') or duration<9:
        return _scale_zones([(0.0,duration,1.0)],duration,speed_multiplier,preserve_start,preserve_end)
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-ss',str(start),'-i',str(source),'-vn','-t',str(duration),'-ac','1','-ar','8000','-f','s16le','pipe:1']
    p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    raw=p.stdout
    if p.returncode or len(raw)<4000:
        return _scale_zones([(0.0,duration,1.0)],duration,speed_multiplier,preserve_start,preserve_end)
    import array
    vals=array.array('h'); vals.frombytes(raw[:len(raw)//2*2])
    bin_samples=2000; active=[False]*math.ceil(len(vals)/bin_samples)
    shot_bins=[]
    for i in range(len(active)):
        chunk=vals[i*bin_samples:(i+1)*bin_samples]
        if not chunk: continue
        rms=math.sqrt(sum(v*v for v in chunk)/len(chunk))/32768
        peak=max(abs(v) for v in chunk)/32768
        high=math.sqrt(sum((chunk[j]-chunk[j-1])**2 for j in range(1,len(chunk)))/max(1,len(chunk)-1))/65536
        ratio=high/(rms+.0001)
        if peak>.035 and peak/(rms+.0001)>1.25 and ratio>.10:
            shot_bins.append(i)
    # Preserve a little approach and payoff around every firing transient.
    for i in shot_bins:
        lo=max(0,i-16); hi=min(len(active),i+20)
        for j in range(lo,hi): active[j]=True
    # Keep the intro phrase and the match ending at natural speed.
    for j in range(min(len(active),12)): active[j]=True
    for j in range(max(0,len(active)-20),len(active)): active[j]=True
    # Fill short gaps between bursts so the speed does not flicker during a fight.
    i=0
    while i<len(active):
        if active[i]: i+=1; continue
        j=i
        while j<len(active) and not active[j]: j+=1
        if i>0 and j<len(active) and (j-i)*.25<=1.5:
            for k in range(i,j): active[k]=True
        i=j
    zones=[]; i=0
    while i<len(active):
        j=i+1
        while j<len(active) and active[j]==active[i]: j+=1
        a=i*.25; b=min(duration,j*.25)
        speed=1.0 if active[i] or b-a<2 else 1.5
        if zones and zones[-1][2]==speed: zones[-1]=(zones[-1][0],b,speed)
        else: zones.append((a,b,speed))
        i=j
    if zones and zones[-1][1]<duration:
        zones.append((zones[-1][1],duration,1.0))
    return _scale_zones(zones or [(0.0,duration,1.0)],duration,speed_multiplier,preserve_start,preserve_end)

def _video_retime(duration,zones):
    """Build a continuous setpts expression matching the audio speed zones."""
    if len(zones)==1 and zones[0][2]==1.0:
        return f'trim=start=0:duration={duration},setpts=PTS-STARTPTS'
    terms=[]; elapsed=0.0
    for i,(a,b,speed) in enumerate(zones):
        expr=f'{elapsed:.6f}+(T-{a:.6f})/{speed:.6f}'
        if i<len(zones)-1: terms.append(f'if(lt(T,{b:.6f}),{expr},')
        else: terms.append(expr+')'*len(terms))
        elapsed+=(b-a)/speed
    expr=''.join(terms)
    return f"trim=start=0:duration={duration},setpts='{expr}/TB'"

def _audio_retime(index,duration,zones,has_audio):
    """Retiming audio in the same pieces as video keeps the mux synchronized."""
    pieces=[]
    if has_audio:
        split_labels=''.join(f'[as{i}]' for i in range(len(zones)))
        pieces.append(f'[{index}:a:0]asplit={len(zones)}{split_labels}')
    for n,(a,b,speed) in enumerate(zones):
        label=f'ap{n}'
        if has_audio:
            pieces.append(f'[as{n}]atrim=start={a:.6f}:end={b:.6f},asetpts=PTS-STARTPTS,atempo={speed:.6f}[{label}]')
        else:
            pieces.append(f'anullsrc=r=48000:cl=stereo,atrim=duration={(b-a)/speed:.6f},asetpts=PTS-STARTPTS[{label}]')
    labels=''.join(f'[ap{i}]' for i in range(len(zones)))
    pieces.append(f'{labels}concat=n={len(zones)}:v=0:a=1[retimed]')
    pieces.append('[retimed]loudnorm=I=-16:TP=-1.5:LRA=11[a]')
    return ';'.join(pieces)

def render(source,out,start,end,info,layout='nocam',game='default',subtitle=None,cam=None,pan=0,overlay_asset=None,speed_multiplier=1.0,preserve_start=0.0,preserve_end=0.0):
    duration=end-start
    zones=_pace_zones(source,start,duration,info,speed_multiplier=speed_multiplier,preserve_start=preserve_start,preserve_end=preserve_end)
    retime=_video_retime(duration,zones)
    try: out_fps=min(60.0,float(Fraction(str(info.get('fps','30/1')))))
    except Exception: out_fps=30.0
    if out_fps<1: out_fps=30.0
    fps=f'{out_fps:.3f}'.rstrip('0').rstrip('.')
    filters=[]; v='[v]'; inputs=[]
    if layout=='streamer' and cam:
        ratio,_=pillarbox_crop(info['width'],info['height'],game)
        filters.append(f"[0:v]{retime},scale=1080:730:force_original_aspect_ratio=increase,crop=1080:730[face]")
        filters.append(f"[1:v]{retime},crop={ratio}:ih:(in_w-{ratio})/2:0,scale=1080:1190:force_original_aspect_ratio=increase,crop=1080:1190,fps={fps},format=yuv420p[game]")
        filters.append('[face][game]vstack=inputs=2[v]'); inputs=['-ss',str(start),'-i',str(cam),'-ss',str(start),'-i',str(source)]; v='[v]'; index=1
    else:
        ratio,offset=pillarbox_crop(info['width'],info['height'],game)
        x=f"(in_w-{ratio})/2"
        if game=='codm': x=f"(in_w-{ratio})/2"
        base=f"crop={ratio}:ih:{x}:0"
        if game=='codm' or layout=='codm':
            # Preserve the entire landscape gameplay frame. Scale it into a
            # centered, readable band and fill the portrait canvas with a blur.
            filters.append(f"[0:v]{retime},split[bg][fg]")
            filters.append('[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:3[blur]')
            filters.append('[fg]scale=1080:1920:force_original_aspect_ratio=decrease[game]')
            game_h=min(1920,round(1080*info['height']/info['width']))
            panel_h=max(0,(1920-game_h)//2); panel_y=(1920+game_h)//2
            if overlay_asset and panel_h>=100:
                filters.append('[blur][game]overlay=(W-w)/2:(H-h)/2[stage]')
                filters.append(f'[1:v]scale=1080:{panel_h}:force_original_aspect_ratio=increase,crop=1080:{panel_h}[card]')
                filters.append(f'[stage][card]overlay=0:{panel_y}:shortest=1,fps={fps},format=yuv420p[v]')
                inputs=['-ss',str(start),'-i',str(source),'-loop','1','-i',str(overlay_asset)]
            else:
                filters.append(f'[blur][game]overlay=(W-w)/2:(H-h)/2,fps={fps},format=yuv420p[v]')
                inputs=['-ss',str(start),'-i',str(source)]
            if subtitle: filters.append(f"[v]ass='{ass_filter_path(subtitle)}'[vout]"); v='[vout]'
        elif layout=='nocam':
            filters.append(f"[0:v]{retime},{base},split[bg][fg]")
            filters.append('[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:2[blur]')
            filters.append('[fg]scale=1080:1190:force_original_aspect_ratio=decrease[game]')
            game_h=min(1190,round(1080*info['height']/ratio))
            panel_h=max(0,(1920-game_h)//2); panel_y=(1920+game_h)//2
            if overlay_asset and panel_h>=100:
                filters.append('[blur][game]overlay=(W-w)/2:(H-h)/2[stage]')
                filters.append(f'[1:v]scale=1080:{panel_h}:force_original_aspect_ratio=increase,crop=1080:{panel_h}[card]')
                filters.append(f'[stage][card]overlay=0:{panel_y}:shortest=1,fps={fps},format=yuv420p[v]')
                inputs=['-ss',str(start),'-i',str(source),'-loop','1','-i',str(overlay_asset)]
            else:
                filters.append(f'[blur][game]overlay=(W-w)/2:(H-h)/2,fps={fps},format=yuv420p[v]')
                inputs=['-ss',str(start),'-i',str(source)]
            if subtitle: filters.append(f"[v]ass='{ass_filter_path(subtitle)}'[vout]"); v='[vout]'
        else:
            vf=f"{base},scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps={fps},format=yuv420p"
            if subtitle: vf+=f",ass='{ass_filter_path(subtitle)}'"
            filters.append(f"[0:v]{retime},{vf}[v]")
        if not inputs: inputs=['-ss',str(start),'-i',str(source)]
        v=v if layout=='nocam' else '[v]'; index=0
    graph=';'.join(filters)
    if layout=='streamer' and subtitle: graph+=f";[v]ass='{ass_filter_path(subtitle)}'[vout]"; v='[vout]'
    audio=_audio_retime(index,duration,zones,bool(info.get('audio')))
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-y',*inputs]
    cmd+=['-filter_complex',graph+';'+audio,'-map',v,'-map','[a]','-c:v','libx264','-preset','ultrafast','-crf','19','-pix_fmt','yuv420p','-r',fps,'-c:a','aac','-b:a','192k','-stats_period','5','-progress','pipe:1',str(out)]
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',errors='replace')
    output_duration=sum((b-a)/speed for a,b,speed in zones)
    last=-1
    for line in proc.stdout:
        if line.startswith('out_time_ms='):
            try:
                percent=min(100,int(int(line.split('=',1)[1])/1000000/output_duration*100))
                if percent>=last+10:
                    print(f'Rendering {out.name}: {percent}%',flush=True); last=percent
            except (ValueError,ZeroDivisionError): pass
    err=proc.stderr.read(); code=proc.wait()
    if code:
        raise RuntimeError(f'FFmpeg render failed (exit {code}): {err[-5000:]}')
