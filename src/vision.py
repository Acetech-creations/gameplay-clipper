import base64, json, logging, subprocess, urllib.request
log=logging.getLogger(__name__)
def sample_frames(path,start,end,count=5):
    frames=[]
    for i in range(count):
        t=start+(end-start)*(i+.5)/count
        p=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-ss',str(t),'-skip_frame','nokey','-i',str(path),'-frames:v','1','-vf','scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2','-f','image2pipe','-vcodec','mjpeg','pipe:1'],capture_output=True)
        if p.returncode==0 and p.stdout: frames.append(base64.b64encode(p.stdout).decode())
    return frames
def describe(path,start,end,host,model):
    frames=sample_frames(path,start,end)
    if not model: log.warning('Vision model unset; continuing without visual ranking'); return {}
    try:
        body=json.dumps({'model':model,'prompt':'Identify the videogame and summarize visible action. Choose game as codm, gta6, or default. Use clear HUD evidence only. Return JSON with game and confidence 0 to 1.','images':frames,'stream':False,'format':{'type':'object','properties':{'game':{'type':'string','enum':['codm','gta6','default']},'confidence':{'type':'number'}},'required':['game','confidence'],'additionalProperties':False},'think':False,'options':{'temperature':0,'num_predict':80}}).encode()
        req=urllib.request.Request(host.rstrip('/')+'/api/generate',data=body,headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=30) as r: return json.loads(json.loads(r.read().decode())['response'])
    except Exception as e: log.warning('Vision ranking unavailable: %s',e); return {}

def classify_game(path,duration,host,model,models):
    names=[str(path).lower()]
    fallback='default'
    if any(x in names[0] for x in ('codm','cod_mobile','call of duty','callofduty','cod sm','cod_','cod-')): fallback='codm'
    if 'gta' in names[0]: fallback='gta6'
    if fallback!='default': return fallback
    if model not in models:
        log.warning('Local game-detection model %s is not installed; using filename hint or default',model); return fallback
    result=describe(path,0,duration,host,model)
    game=result.get('game'); confidence=float(result.get('confidence',0))
    if game in ('codm','gta6','default') and confidence>=.45: return game
    log.warning('Game detection confidence was low; using filename hint or default')
    return fallback
