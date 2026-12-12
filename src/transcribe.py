import os
def transcribe(path,start,end,game,phrases,device='auto',model='small'):
    # Never let faster-whisper fetch model weights from the network implicitly.
    import os
    if os.environ.get('ENABLE_WHISPER','0').lower() not in ('1','true','yes'):
        return []
    try:
        from faster_whisper import WhisperModel
        actual='cuda' if device=='auto' else device
        try: engine=WhisperModel(model,device=actual,compute_type='float16' if actual=='cuda' else 'int8')
        except Exception: engine=WhisperModel(model,device='cpu',compute_type='int8')
        prompt=' '.join(phrases+game.get('prompt_terms',[]))
        segments,_=engine.transcribe(str(path),clip_timestamps=[start,end],initial_prompt=prompt,vad_filter=True,word_timestamps=True)
        return [{'start':s.start,'end':s.end,'text':s.text.strip(),'confidence':max(0,min(1,1-s.avg_logprob*-0.12)),'words':len(s.text.split())} for s in segments if s.text.strip()]
    except Exception: return []
