import random
def build_ass(path,hook,phrase,speech,use_captions=True,confidence=.6,hook_active=True,display_name=None,intro_phrase=None,intro=False,duration=None):
    def esc(s): return str(s).replace('\\','\\\\').replace('{','(').replace('}',')')
    lines=['[Script Info]','ScriptType: v4.00+','PlayResX: 1080','PlayResY: 1920','[V4+ Styles]','Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV','Style: Default,Arial,52,&H00FFFFFF,&HAA000000,1,1,3,0,2,40,160,0','Style: Brand,Arial,48,&H00FFFFFF,&H88000000,1,3,8,0,8,30,30,0','Style: IntroWhite,Arial,68,&H00F5F5FA,&HAA000000,1,1,5,2,8,30,30,0','Style: IntroGold,Arial,68,&H0069C6F6,&HAA000000,1,1,5,2,8,30,30,0','[Events]','Format: Layer,Start,End,Style,Text']
    def tc(x):
        x=max(0,x); h=int(x//3600); m=int(x%3600//60); s=x%60; return f'{h}:{m:02}:{s:05.2f}'
    def add(a,b,y,t): lines.append(f'Dialogue: 0,{tc(a)},{tc(b)},Default,{{\\an8\\pos(540,{y})}}{esc(t)}')
    def add_style(a,b,style,y,t): lines.append(f'Dialogue: 1,{tc(a)},{tc(b)},{style},{{\\an8\\pos(540,{y})}}{esc(t)}')
    if display_name: add_style(0,duration or 3600,'Brand',76,display_name)
    if intro and intro_phrase:
        # Split custom phrases at the most balanced word boundary so users can
        # change the branding config without editing Python source.
        words=str(intro_phrase).strip().upper().split()
        if words:
            if len(words)==1: first,second=' '.join(words),''
            else:
                split=min(range(1,len(words)),key=lambda i:abs(len(' '.join(words[:i]))-len(' '.join(words[i:]))))
                first,second=' '.join(words[:split]),' '.join(words[split:])
            add_style(0,min(3,duration or 3),'IntroWhite',175,first)
            if second: add_style(0,min(3,duration or 3),'IntroGold',255,second)
    if hook: add(0,4.5,635,hook)
    if phrase: add(0,4.5,655,phrase)
    if use_captions and confidence>=.55:
        for seg in speech:
            if hook_active and seg['start']<1.5: continue
            words=seg['text'].split()
            for i in range(0,len(words),4): add(seg['start'],seg['end'],735+((i//4)%2)*75,' '.join(words[i:i+4]))
    with open(path,'w',encoding='utf-8-sig') as f: f.write('\n'.join(lines)+'\n')
