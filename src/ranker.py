import json,re,logging,urllib.request
log=logging.getLogger(__name__)
def validate(obj,duration,min_sec,max_sec):
    if not isinstance(obj,dict): raise ValueError('Expected JSON object')
    for k in ('start','end','hook','score','catchphrase_id'):
        if k not in obj: raise ValueError(f'Missing {k}')
    a=float(obj['start']); b=float(obj['end']); score=float(obj['score'])
    if a<0 or b>duration or b<=a or not min_sec<=b-a<=max_sec: raise ValueError('Clip bounds/duration invalid')
    hook=str(obj['hook']).strip()
    if not 4<=len(hook.split())<=7: raise ValueError('Hook must have 4-7 words')
    if not 0<=score<=100: raise ValueError('Score outside bounds')
    teaser=float(obj.get('teaser_start',0))
    if not 0<=teaser<=1.5: raise ValueError('Invalid teaser_start')
    obj.update(start=a,end=b,score=score,teaser_start=teaser)
    return obj
def decode_response(text,duration,min_sec,max_sec,candidates=None,phrase_ids=None):
    try: raw=json.loads(text)
    except json.JSONDecodeError:
        m=re.search(r'\{.*\}',text,re.S)
        if not m: raise ValueError('No JSON object')
        raw=json.loads(m.group())
    if isinstance(raw,dict) and 'clips' in raw: raw=raw['clips']
    if isinstance(raw,dict): raw=[raw]
    if not isinstance(raw,list): raise ValueError('Expected clip array')
    result=[validate(x,duration,min_sec,max_sec) for x in raw]
    if candidates is not None:
        for item in result:
            if not any(item['start']>=a and item['end']<=b for a,b in candidates):
                raise ValueError('Clip bounds must stay inside a detected candidate window')
    if phrase_ids is not None:
        for item in result:
            if item['catchphrase_id'] is not None and item['catchphrase_id'] not in phrase_ids:
                raise ValueError('Unknown catchphrase ID')
    return result
def feedback_prompt(history,winners):
    recent='; '.join(f'{h or ""}/{c or "none"}' for h,c in history) or 'none'
    return f'Recent hooks/catchphrases to avoid: {recent}. Past winners and metrics: {winners}'
def bounds(window):
    return (float(window['start']),float(window['end'])) if isinstance(window,dict) else (float(window[0]),float(window[1]))
def decode_rank_response(text,candidates,min_sec,max_sec,phrases):
    try: raw=json.JSONDecoder().raw_decode(text.strip())[0]
    except json.JSONDecodeError:
        m=re.search(r'\[|\{',text)
        if not m: raise ValueError('No JSON result')
        raw=json.JSONDecoder().raw_decode(text[m.start():].lstrip())[0]
    if isinstance(raw,list) and raw and all(isinstance(x,int) for x in raw):
        indices=raw
        if len(indices)>len(candidates) or len(set(indices))!=len(indices): raise ValueError('Invalid candidate selection list')
        hooks={'codm':'A clean clutch changes everything','gta6':'Chaos turned into a wild escape','default':'Wait for that unexpected moment'}
        return [{'candidate_index':i,'start':bounds(candidates[i])[0],'end':bounds(candidates[i])[1],'hook':hooks.get('default'),'catchphrase_id':None,'score':90-j,'teaser_start':0} for j,i in enumerate(indices) if 0<=i<len(candidates) and min_sec<=bounds(candidates[i])[1]-bounds(candidates[i])[0]<=max_sec]
    if isinstance(raw,dict): raw=raw.get('clips',[raw])
    if not isinstance(raw,list): raise ValueError('Expected JSON array')
    phrase_ids={x['id'] for x in phrases}; result=[]; seen=set()
    for item in raw:
        if not isinstance(item,dict): raise ValueError('Each clip result must be an object')
        idx=int(item['candidate_index'])
        if idx<0 or idx>=len(candidates) or idx in seen: raise ValueError('Invalid or repeated candidate index')
        seen.add(idx); start,end=bounds(candidates[idx])
        if not min_sec<=end-start<=max_sec: continue
        item.update(start=start,end=end)
        item.setdefault('teaser_start',0)
        result.append(validate(item,max(end for _,end in candidates),min_sec,max_sec))
        if result[-1]['catchphrase_id'] is not None and result[-1]['catchphrase_id'] not in phrase_ids:
            result.pop(); raise ValueError('Unknown catchphrase ID')
    return result
def rank(path,candidates,vision_rows,transcripts,host,model,history,winners,duration,min_sec,max_sec,phrases):
    summaries=[]
    for i,window in enumerate(candidates):
        a,b=bounds(window)
        words=[s.get('text','') for s in transcripts if a<=s.get('start',-1)<=b]
        summaries.append({'candidate_index':i,'duration_sec':round(b-a,1),'motion_score':round(float(candidates[i].get('motion',0)),4) if isinstance(candidates[i],dict) else 0,'audio_burst_score':round(float(candidates[i].get('audio',0)),4) if isinstance(candidates[i],dict) else 0,'gunfire_impulses':int(candidates[i].get('gunfire',0)) if isinstance(candidates[i],dict) else 0,'combat_hud_score':round(float(candidates[i].get('combat',0)),4) if isinstance(candidates[i],dict) else 0,'kill_counter_change':round(float(candidates[i].get('kills',0)),3) if isinstance(candidates[i],dict) else 0,'speech':' '.join(words)[:140]})
    data={'candidates':summaries,'feedback':feedback_prompt(history,winners),'catchphrase_ids':[x['id'] for x in phrases]}
    prompt=('Rank every distinct candidate index for exciting gameplay. Strongly prefer gunfire impulses and kill-counter increases, then enemy health-bar/killfeed changes. Avoid driving, flying, menus, looting, and routine movement. '
            'Return all input indices exactly once as a JSON array of integers, best first. Do not invent indices. Inputs: '+json.dumps(data,ensure_ascii=False,separators=(',',':')))
    schema={'type':'array','items':{'type':'integer'},'maxItems':len(candidates)}
    for attempt in range(2):
        body=json.dumps({'model':model,'prompt':prompt,'stream':False,'format':schema,'think':False,'options':{'temperature':0,'num_predict':96}}).encode()
        req=urllib.request.Request(host.rstrip('/')+'/api/generate',data=body,headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=60) as res: answer=json.loads(res.read().decode())['response']
        try: return decode_rank_response(answer,candidates,min_sec,max_sec,phrases)
        except Exception as e:
            if attempt: raise
            prompt+='\nPrevious response invalid ('+str(e)+'). Return valid strict JSON only.'
