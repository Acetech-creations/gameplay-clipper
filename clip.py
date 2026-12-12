import argparse,hashlib,json,os,pathlib,shutil,sys,time,logging,datetime,random,subprocess,tempfile
import urllib.request,urllib.error
from src.probe import probe
from src.candidates import detect_peak_candidates
from src.transcribe import transcribe
from src.subtitles import build_ass
from src.render import render
from src.memory import recent,winner_summary,record
logging.basicConfig(level=logging.INFO,format='%(levelname)s: %(message)s')
FROZEN=bool(getattr(sys,'frozen',False))
ROOT=pathlib.Path(sys.executable).resolve().parent if FROZEN else pathlib.Path(__file__).resolve().parent
BUNDLE_ROOT=pathlib.Path(getattr(sys,'_MEIPASS',ROOT))
def resource_path(relative):
    external=ROOT/relative
    return external if external.exists() else BUNDLE_ROOT/relative
def cache_root():
    if FROZEN:
        base=pathlib.Path(os.environ.get('LOCALAPPDATA',str(pathlib.Path.home()/'AppData'/'Local')))
        return base/'GameplayClipper'/'cache'
    return ROOT/'cache'
def load_branding():
    defaults={'name':'#yb_ace亗','intro_phrase':'Tryna clutch lobbies till I go Pro','panel_image':'assets/lower_panel_cards.png'}
    try: defaults.update(json.loads(resource_path('config/branding.json').read_text(encoding='utf-8')))
    except Exception: pass
    return defaults
BRANDING=load_branding()
BRAND_NAME=str(BRANDING.get('name','#yb_ace亗'))
BRAND_INTRO=str(BRANDING.get('intro_phrase','Tryna clutch lobbies till I go Pro'))
BRAND_IMAGE=resource_path(str(BRANDING.get('panel_image','assets/lower_panel_cards.png')))
def output_root():
    return pathlib.Path(os.environ.get('CLIPS_DIR',str(pathlib.Path.home()/'Downloads'/'clips'))).expanduser()
def metadata_root():
    return pathlib.Path(os.environ.get('CLIP_METADATA_DIR',str(pathlib.Path.home()/'Downloads'/'clips_metadata'))).expanduser()
def env():
    # Portable releases keep user settings beside the app, and bundle FFmpeg.
    bundled_ffmpeg=ROOT/'ffmpeg'/'bin'
    if bundled_ffmpeg.is_dir(): os.environ['PATH']=str(bundled_ffmpeg)+os.pathsep+os.environ.get('PATH','')
    p=ROOT/'.env'
    if p.exists():
        for line in p.read_text(encoding='utf8').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                k,v=line.split('=',1); os.environ.setdefault(k.strip(),v.strip().strip('"\''))
    os.environ.setdefault('OLLAMA_HOST','localhost:11434'); os.environ.setdefault('OLLAMA_TEXT_MODEL','qwen3:1.7b'); os.environ.setdefault('OLLAMA_VISION_MODEL','qwen3-vl:2b'); os.environ.setdefault('WHISPER_MODEL','small'); os.environ.setdefault('WHISPER_DEVICE','auto')
    os.environ.setdefault('USE_OLLAMA','1')
def ollama_models(host):
    url=host if host.startswith(('http://','https://')) else 'http://'+host
    req=urllib.request.Request(url.rstrip('/')+'/api/tags',headers={'Accept':'application/json'})
    with urllib.request.urlopen(req,timeout=2) as r: return url,[x.get('name','') for x in json.loads(r.read().decode()).get('models',[])]
def key(path):
    st=path.stat(); h=hashlib.sha256(); h.update(b'branded-fast-paced-gunfight-compilation-v28:'); h.update(str(output_root()).lower().encode()); h.update(str(metadata_root()).lower().encode()); h.update(f'{st.st_size}:{st.st_mtime_ns}'.encode());
    h.update(BRAND_NAME.encode('utf-8')); h.update(BRAND_INTRO.encode('utf-8'))
    if BRAND_IMAGE.exists(): h.update(BRAND_IMAGE.read_bytes())
    with path.open('rb') as f: h.update(f.read(1024*1024))
    return h.hexdigest()
def inputs(paths):
    exts={'.mp4','.mkv','.mov','.avi','.webm','.m4v'}
    return [p for arg in paths for p in ([pathlib.Path(arg)] if pathlib.Path(arg).is_file() else pathlib.Path(arg).rglob('*') if pathlib.Path(arg).is_dir() else []) if p.is_file() and p.suffix.lower() in exts]
def finished(path):
    a=path.stat().st_size; time.sleep(5); return path.exists() and path.stat().st_size==a
def process(path,args,game,layout):
    logging.info('Starting %s',path)
    digest=key(path); cache=cache_root()/digest; cache.mkdir(parents=True,exist_ok=True)
    marker=cache/'done.json'
    if marker.exists() and not args.rebuild_cache: logging.info('Cache hit: %s',path); return
    logging.info('Probing video streams')
    info=probe(path); (cache/'probe.json').write_text(json.dumps({k:v for k,v in info.items() if k!='raw'}))
    host=os.environ['OLLAMA_HOST']; host=host if host.startswith(('http://','https://')) else 'http://'+host
    if game=='auto':
        fallback='codm' if any(x in str(path).lower() for x in ('codm','cod_mobile','call of duty','callofduty','cod sm')) else 'gta6' if 'gta' in str(path).lower() else 'default'
        if fallback!='default': game=fallback
        elif not args.watch and sys.stdin.isatty():
            choice=input('Could not identify game from filename. Enter C for CODM, G for GTA, or D for default: ').strip().lower()
            game='codm' if choice.startswith('c') else 'gta6' if choice.startswith('g') else 'default'
        else: game='default'
        logging.info('Detected game preset: %s',game)
    logging.info('Duration %.1fs, resolution %dx%d; scanning for high-motion and audio-burst moments',info['duration'],info['width'],info['height'])
    candidates=detect_peak_candidates(path,info['duration'],args.min_sec,args.max_sec,16,lambda t,d,s: logging.info('Scanned %d/%d seconds for %s',int(t),int(d),s))
    # Keep the source's end-of-match Victory/Game Over screen when combat was
    # detected near the end of the recording.
    for w in candidates:
        if info['duration']-w['end']<=30: w['end']=info['duration']
    if not candidates: candidates=[{'start':0,'end':min(info['duration'],args.max_sec),'motion':0,'audio':0,'score':0}]
    cfg=json.loads(resource_path('config/games.json').read_text())[game]; cf=json.loads(resource_path('config/catchphrases.json').read_text())['catchphrases']
    # Whisper is run on candidate windows only.
    speech=[]
    for w in candidates: speech+=transcribe(path,w['start'],w['end'],cfg,[x['text'] for x in cf],os.environ['WHISPER_DEVICE'],os.environ['WHISPER_MODEL'])
    logging.info('Found %d candidate window(s)',len(candidates))
    # Prefer the configured local Ollama model when it is available; no remote services are used.
    # Activity windows are already sorted by duration; speech confidence is a small local bonus.
    selected=[]
    if len(candidates)<=8 and os.environ.get('USE_OLLAMA','1').lower() not in ('0','false','no'):
        try:
            host,models=ollama_models(os.environ['OLLAMA_HOST'])
            model=os.environ['OLLAMA_TEXT_MODEL']
            if model not in models: raise RuntimeError(f"Model '{model}' is not pulled. Run: ollama pull {model}")
            logging.info('Ranking candidates with local Ollama model %s',model)
            from src.ranker import rank
            selected=rank(path,candidates,[],speech,host,model,recent(5),winner_summary()[:500],info['duration'],args.min_sec,args.max_sec,cf)
        except Exception as e: logging.warning('Local Ollama ranker unavailable; using offline ranking: %s',e)
    if not selected:
        logging.info('Using offline activity ranking')
        for w in candidates:
            a,b=w['start'],w['end']
            if b-a<args.min_sec or (b-a>args.max_sec and not w.get('fight')): continue
            local_speech=[s for s in speech if a<=s.get('start',-1)<=b]
            bonus=min(15,round(sum(max(0,s.get('confidence',0)) for s in local_speech)*2))
            selected.append({'start':a,'end':b,'hook':'A clean clutch changes everything','catchphrase_id':None,'score':min(100,round(w['score']*80+20+bonus)),'teaser_start':0})
    # Include every spread peak in the compilation even if Ollama returns only
    # part of its requested ranking; score order remains the deterministic fallback.
    known={item.get('candidate_index') for item in selected if item.get('candidate_index') is not None}
    by_window={(round(w['start'],3),round(w['end'],3)):i for i,w in enumerate(candidates)}
    known.update(by_window.get((round(item['start'],3),round(item['end'],3))) for item in selected)
    for i,w in enumerate(candidates):
        if i in known or w['end']-w['start']<args.min_sec or (w['end']-w['start']>args.max_sec and not w.get('fight')): continue
        selected.append({'candidate_index':i,'start':w['start'],'end':w['end'],'hook':'','catchphrase_id':None,'score':round(w['score']*100),'teaser_start':0})
    # Keep all detected fight intervals, then accelerate them enough to target
    # roughly one quarter of the source duration instead of dropping fights.
    selected=[item for item in selected if args.min_sec<=float(item['end'])-float(item['start'])<=args.max_sec]
    selected.sort(key=lambda x:x['start'])
    source_clip_seconds=sum(float(item['end'])-float(item['start']) for item in selected)
    target_seconds=max(1.0,info['duration']*.25)
    speed_multiplier=min(4.0,max(1.0,source_clip_seconds/target_seconds))
    logging.info('Keeping all %d selected segments; targeting about 25%% of source length with up to %.2fx speed',len(selected),speed_multiplier)
    hooks={'codm':'','gta6':'','default':''}
    for item in selected: item['hook']=hooks[game]
    if args.top>0: selected=selected[:args.top]
    logging.info('Selected %d peak moments across the recording for one compilation',len(selected))
    batch=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+path.stem
    clips_dir=output_root(); clips_dir.mkdir(parents=True,exist_ok=True)
    meta_dir=metadata_root()/batch; meta_dir.mkdir(parents=True,exist_ok=True)
    segments=[]
    with tempfile.TemporaryDirectory(prefix='compile_',dir=cache) as temp_name:
      temp=pathlib.Path(temp_name); concat=[]
      for n,item in enumerate(selected,1):
        a,b=item['start'],item['end']; phrase=next((x['text'] for x in cf if x['id']==item.get('catchphrase_id')),None)
        ass=meta_dir/f'clip_{n:02}.ass'; build_ass(ass,'',None,speech,confidence=max([s['confidence'] for s in speech],default=0),hook_active=False,display_name=BRAND_NAME,intro_phrase=BRAND_INTRO,intro=n==1,duration=b-a)
        part=temp/f'part_{n:02}.mp4'
        logging.info('Rendering peak %d/%d (source %.1f–%.1fs)',n,len(selected),a,b)
        render(path,part,a,b,info,layout,game,str(ass),args.cam_file,overlay_asset=str(BRAND_IMAGE),speed_multiplier=speed_multiplier,preserve_start=3.0 if n==1 else 0.0,preserve_end=5.0 if n==len(selected) else 0.0)
        win=next((w for w in candidates if abs(w['start']-a)<.01),{})
        segments.append({'start':a,'end':b,'hook':item['hook'],'catchphrase_id':item.get('catchphrase_id'),'score':item['score'],'signals':{k:win.get(k,0) for k in ('motion','audio','combat','kills','gunfire')}})
        concat.append(f"file '{part.as_posix()}'")
        record(item['hook'],item.get('catchphrase_id'))
      list_file=temp/'concat.txt'; list_file.write_text('\n'.join(concat)+'\n',encoding='utf-8')
      out=clips_dir/f'{batch}.mp4'
      logging.info('Joining %d peak moments into %s',len(selected),out)
      subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(list_file),'-c','copy','-movflags','+faststart',str(out)],check=True,capture_output=True)
    thumb_start=(selected[0]['start']+selected[0]['end'])/2
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-ss',str(thumb_start),'-i',str(path),'-frames:v','1',str(meta_dir/f'{batch}_thumb.jpg')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    total=sum(x['end']-x['start'] for x in segments)
    meta={'source':str(path),'game':game,'compilation':True,'duration':total,'segments':segments,'branding':{'name':BRAND_NAME,'intro':BRAND_INTRO,'intro_seconds':3},'captions':{'reels':f'{game.upper()} peak moments','shorts':f'{game.upper()} peak moments','tiktok':f'{game.upper()} peak moments'}}
    (meta_dir/f'{batch}.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2))
    marker.write_text(json.dumps({'source':str(path),'compilation':str(out),'segments':len(selected)}))
    logging.info('Finished. Compilation: %s | Metadata: %s',out,meta_dir)
def main():
    env(); p=argparse.ArgumentParser(); p.add_argument('inputs',nargs='*'); p.add_argument('--game',choices=['auto','codm','gta6','default'],default='auto'); p.add_argument('--streamer',action='store_true'); p.add_argument('--cam-file'); p.add_argument('--top',type=int,default=0,help='optional cap on fight segments; default includes every detected fight'); p.add_argument('--min-sec',type=float,default=18); p.add_argument('--max-sec',type=float,default=90,help='maximum length of one fight segment');  p.add_argument('--rebuild-cache',action='store_true'); p.add_argument('--retrim'); p.add_argument('--watch',action='store_true'); args=p.parse_args()
    if args.retrim:
        source_json=pathlib.Path(args.retrim); meta=json.loads(source_json.read_text(encoding='utf8')); src=pathlib.Path(meta['source']); info=probe(src)
        batch=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_retrim'; clips_dir=output_root(); clips_dir.mkdir(parents=True,exist_ok=True); meta_dir=metadata_root()/batch; meta_dir.mkdir(parents=True,exist_ok=True)
        ass=meta_dir/'clip_01.ass'; build_ass(ass,'',None,[],False,0,False,BRAND_NAME,BRAND_INTRO,True,float(meta['end'])-float(meta['start']))
        render(src,clips_dir/f'{batch}_clip_01.mp4',float(meta['start']),float(meta['end']),info,'streamer' if args.streamer else 'nocam',args.game,str(ass),args.cam_file,overlay_asset=str(BRAND_IMAGE))
        meta['retrimmed_from']=str(source_json); (meta_dir/'clip_01.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)); return
    # Compatible positional mode for the batch launcher: file [game] [streamer|nocam].
    positional=list(args.inputs)
    if len(positional)>1 and positional[-1] in ('codm','gta6','default','auto'): args.game=positional.pop()
    layout='streamer' if args.streamer or (positional and positional[-1]=='streamer') else 'nocam'
    if positional and positional[-1] in ('streamer','nocam'): positional.pop()
    if not positional: p.error('supply one or more videos/folders')
    done=set()
    if args.watch: logging.info('Watching input paths every 2 seconds. Ctrl+C to stop.')
    logging.info('Whisper captions are disabled by default to keep processing offline; set ENABLE_WHISPER=1 only when model weights are already installed locally.')
    while True:
        for f in inputs(positional):
            try:
                if not args.watch or finished(f):
                    h=key(f)
                    if h not in done: process(f,args,args.game,layout); done.add(h)
            except Exception as e: logging.error('%s: %s',f,e)
        if not args.watch: break
        time.sleep(2)
if __name__=='__main__': main()
