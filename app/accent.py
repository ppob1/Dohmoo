"""Restricted ASR corrections. Never rewrite dictated text or arbitrary names."""
import re,speechintent,appintent
def repair(raw):
    s=raw.strip()
    if re.search('输入|写入|打字|填写|记下|复制|粘贴|写下|不要|别|取消|不能|不用|先不|发送|删除|搜索|密码|转账',s):return raw
    if re.search('转述|引用|不要|禁止|假如|如果|说|[?？“”「」]',s):return raw
    if appintent.request(s)=='dsh':return '打开DSH'
    command=speechintent.short_command(s)
    if command:return command
    s=re.sub('[。！？，,\\s]','',s)
    if s in ('急停','紧急停止','立刻停下','马上停下','快停下','请紧急停止','请停手'):return '停一下'
    m=re.fullmatch(r'(继续)?(?:经营|晶莹|金银|经银)宝石(?:工坊|攻防|功方|公方|工房|工防)([一二两三四五六七八九十0-9]{1,2})?(?:单|胆|代)?',s)
    if m and not (m[1] and m[2]):return (m[1] or '')+'经营宝石工坊'+(m[2]+'单' if m[2] else '')
    if s.startswith(('用剂能','用技能够')):s='用技能'+s[3:]
    if re.match('^(记住(?:一个)?技能|执行技能|查看我的技能)(沉间|陈间)准备',s):return s.replace('沉间准备','晨间准备').replace('陈间准备','晨间准备')
    if s.startswith('用技能依'):return '用技能一'+s[4:]
    lead=r'(?:请|帮我|麻烦你|你帮我|请你|给我|我想|能不能|先|把|请帮我)*'
    ask=lead+r'(?:打开|打凯|打卡|大开|打看|打该|启动|调出|切换到|切到|开一下)(?:一下)?(?:我的)?'
    names={'微信':'微信|微新|微星|威信|维信|微信儿|未信|围信|威星|微性','记事本':'记事本|即事本|记室本|记湿本|记视本|记四本|技术本|记世本|记是本|记式本|记似本|记之本|记事笨','浏览器':'浏览器|刘览器|浏览气|刘兰器|留兰器|流览器|留览器|浏览去','资源管理器':'资源管理器|资源管里器|资原管理器|支援管理器|文件管理器|资源管理气|资源管理去','计算器':'计算器|计算气|计蒜器'}
    for app,variants in names.items():
        tail=r'(?:的)?(?:主窗口|窗口|窗扣|创口|软件|程序)?(?:吧|好吗|一下)?'
        if re.fullmatch(ask+'(?:'+variants+')'+tail,s) or re.fullmatch(lead+'(?:我的)?(?:'+variants+')'+tail+'(?:调出来|打开|叫出来)',s):return '打开'+app
    for cmd,pattern in [('显示编号','显示编号|显示编好|显示变号|显示变好|显示点好|显示边号|显示编浩|显示标号|显示编号儿|显示鞭号|显四编号'),('向下滚动','向下滚动|像下滚动|向下滚洞|往下滚动'),('向上滚动','往上滚动|向上滚动|向上滚洞|向上滚东'),('停一下','停一下|停一哈|停一夏|庭一下|停哈|停下子')]:
        if re.fullmatch(lead+'(?:'+pattern+')',s):return cmd
    m=re.fullmatch(lead+r'(?:电机|点机|点击|点积|惦记|单机|点寄|点一下)(设置|设制|摄制|设子|色置|输录框|输入框|收索框|搜索框|首业|首页|返回|反回)',s)
    if m:return '点击'+{'设制':'设置','摄制':'设置','设子':'设置','色置':'设置','输录框':'输入框','收索框':'搜索框','首业':'首页','反回':'返回'}.get(m[1],m[1])
    return raw

