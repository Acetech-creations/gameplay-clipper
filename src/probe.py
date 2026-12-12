import json, subprocess

def probe(path):
    raw=subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)],text=True)
    data=json.loads(raw); streams=data.get('streams',[])
    v=next((s for s in streams if s.get('codec_type')=='video'),None)
    if not v: raise ValueError('No video stream')
    return {'raw':data,'width':int(v['width']),'height':int(v['height']),'duration':float(data['format'].get('duration',0)),'fps':v.get('avg_frame_rate','0/1'),'video':v,'audio':[s for s in streams if s.get('codec_type')=='audio']}
