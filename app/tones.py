import re,html
MODES=['自动','轻快','温柔','沉稳','原声']
def style(txt,mode='自动'):
    if mode in MODES[1:]:return mode
    if re.search('没听|抱歉|难过|辛苦|没关系|别急|没事|休息|陪|晚安|慢慢|别担心|别怕|遗憾|累了|没完成',txt):return '温柔'
    if re.search('注意|暂停|未能|危险|请先|重试|不确定|需要|停止|确认|请检查|错误|失败',txt):return '沉稳'
    if re.search('你好|欢迎|记住了|赚到|找到了|准备好了|好啦|完成|好了|太棒|好消息|恭喜|开心|听到了|打开了|成功|赚|！',txt):return '轻快'
    return '原声'
def params(mode):
    return {'轻快':(2,2,100,1.12),'温柔':(0,-1,86,.97),'沉稳':(1,-2,94,1.02),'原声':(2,0,100,1.07)}[mode]
def markup(text,mode):
    rate,pitch,volume,_=params(mode)
    chunks=[]
    for s in re.findall(r'[^，。！？；\n]+[，。！？；\n]?',text):
        clean=html.escape(''.join(c for c in s if ord(c)>=32),quote=False)
        p=pitch+(1 if s.endswith('？') else 0)
        chunks.append(f'<pitch absmiddle="{p}">{clean}</pitch>')
        if mode=='温柔' and s.endswith('，'):chunks.append('<silence msec="85"/>')
    return f'<volume level="{volume}">'+''.join(chunks)+'</volume>'

