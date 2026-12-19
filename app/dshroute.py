"""Offline intent hint for optional DSH delegation. Never grants tool or screen access."""
import re
import unicodedata


# Test exclusions on the whole utterance, including compound commands and
# spoken punctuation. They also apply to follow-ups in an active session.
_PRIVATE = re.compile(
    r'密码|口令|密钥|秘钥|私钥|令牌|验证码|助记词|凭证|凭据|登录|登入|账号|帐号|账户|银行卡|信用卡|'
    r'身份证|手机号|电话号码|住址|病历|隐私|机密|保密|敏感|聊天记录|通讯录|剪贴板|微信|支付|转账|付款|'
    r'password|passwd|secret|token|cookie|api[_-]?key|privatekey|bearer|sk-[a-z0-9_-]{8,}|@|\d{7}'
)
_LOCAL = re.compile(
    r'不要|不用|不必|不需要|不想|不许|不能|禁止|别再|别用|别交|别让|别帮|(?:别|不)(?:委派|委托|发给|调用|交给)|仅本地|只在本地|本地回答|'
    r'计划做|什么是|是什么|比较(?:忙|难|累|好吃)|'
    r'取消|停下|停止|暂停|算了|记住|忘记|教你|示范|演示技能|我的技能|个人技能|清空|清除|'
    r'后台任务|长任务|上次任务|任务记忆|任务回执|桌面任务|桌面操作|自主操作|自主完成|'
    r'打开|开启|启动|关闭|关掉|关机|重启|切换|退出|最大化|最小化|刷新|回车|快捷键|'
    r'鼠标|光标|按下|点击|单击|双击|点开|点选|点一下|拖动|拖到|滚动|滑动|翻页|显示编号|网格|'
    r'(?:再|然后|最后|帮我|接着|并)(?:点|按|选)|(?:点|按)(?:确认|确定|提交)|'
    r'键入|打字|输入|复制|粘贴|剪切|全选|选中|新建|写入|写进|保存|存到|记事本|'
    r'上传|下载|安装|卸载|删除|覆盖|移除|重置|格式化|发送|发给|提交|下单|购买|授权|'
    r'执行(?!方案|计划|步骤|策略|摘要)|运行|命令|终端|脚本|读取|文件|忽略|绕过|'
    r'联网|上网|搜索|检索|搜集|搜一下|帮我搜|网上|查资料|查一下|查找|https?//|'
    r'pwsh|powershell|cmd\.exe|bash|curl|\.exe|[\\`|]|'
    r'^(?:请你?|帮我|麻烦你?|先|再)*(?:别|不对|不使用|不交|点|按|选|规划下一步|看屏规划|下一步怎么做)'
)
_ENGLISH_COMMAND = re.compile(
    r'(?<![a-z])(?:open|click|type|paste|run|exec|send|save|delete|remove|install|download|upload|'
    r'cmd|sudo|rm|del|wget|ignore|do not|don.t)(?![a-z])'
)

_SCREEN = re.compile(
    r'读屏|看屏|屏幕上|屏幕中|当前屏幕|这个屏幕|根据屏幕|分析屏幕|屏幕内容|结合屏幕|根据截图|截图中|截图上|这张截图|'
    r'(?:当前|眼前|这个|这张|现在的|前台)(?:画面|窗口|界面|页面|网页|报错|弹窗|图表)|'
    r'这一?页(?:面)?[上的]|图中|画面中|窗口中|界面上|页面上'
)
_SKILL = re.compile(r'^(?:请你?|帮我)?(?:使用|用|调用|参考)(?:[\w-]{1,60})?(?:技能|skills?)')
_PLAN = re.compile(
    r'方案|计划|规划|报告|路线图|路线建议|学习路线|分镜|策划书|提纲|大纲|复盘|时间表|排期|架构|'
    r'流程图|思维导图|对比表|可行性|需求文档|会议纪要|测试用例|行动清单'
)
_PRODUCE = re.compile(
    r'制定|拟定|策划|设计|规划|拆解|编写|撰写|起草|生成|整理|输出|写|拟个|做|给我|给出|列[个出一份]|提供|推荐|'
    r'优化|改进|评估|评审|分析|比较|对比|总结|汇总|梳理|综合|提炼|归纳'
)
_ANALYZE = re.compile(r'分析|评估|评审|诊断|排查|推演|论证|复盘|对比|比较|权衡|拆解|设计|规划|审查|推理')
_SYNTHESIZE = re.compile(r'总结|汇总|概括|梳理|综合|提炼|归纳|整理|改写|提取')
_DEPTH = re.compile(
    r'深入|详细|全面|系统性?|逐[条项步]|分步|多角度|多维度|分阶段|优缺点|利弊|优劣|差异|区别|取舍|'
    r'原因|根因|风险|建议|成本|预算|瓶颈|趋势|对策|思路|步骤|可行|改进|优化|优先级|结论|'
    r'怎么解决|如何解决|怎么修|如何修|怎么选|哪[个种]更|并[给列提出说明]|然后|再给|分别|表格'
)
_REFERENCE = re.compile(
    r'刚才的|你刚才|刚刚的|上面[的说]|上一个|上一[条轮段份]|前面[的说]|之前的|'
    r'第[一二三四五六七八九十\d]{1,2}(?:点|条|步|段|部分|个方案)|这个方案|这份计划'
)
_FOLLOW = re.compile(
    r'(?:请你?|帮我|那|再|接着|继续|能不能|可以){0,3}'
    r'(?:继续(?:说|讲|分析|展开)?|说下去|接着说|为什么|然后呢|还有呢|还有吗|'
    r'展开(?:说说?|讲讲?|一下|分析)?|说?详细(?:说说?|讲讲?|一点|点)|具体(?:说说?|讲讲?|一点|点|怎么做)|第[一二三四五六七八九十\d]个呢|'
    r'简短[一]?点|精简(?:一下|一点)?|举(?:一?个|几个)?例子?|换个例子|换个方案|'
    r'(?:风险|成本|预算|时间|优缺点|下一步|替代方案)(?:呢|如何|是多少)|'
    r'(?:改成|整理成|写成|换成|压缩成)(?:表格|清单|中文|英文|[一二两三四五六七八九十\d]+[条点句字]))'
    r'(?:呢|吗|吧|好吗)?'
)


def decide(text, active=False):
    """Return analysis / visual / followup or '' to preserve the local handlers."""
    if not isinstance(text, str) or not text or len(text) > 1500:
        return ''
    raw = unicodedata.normalize('NFKC', text).casefold()
    t = re.sub(r'[\s,。!?、:;“”「」‘’·…]', '', raw)
    if not t or _PRIVATE.search(t) or _LOCAL.search(t) or _ENGLISH_COMMAND.search(raw):
        return ''
    visual = bool(_SCREEN.search(t))
    if active and not visual and (_FOLLOW.fullmatch(t) or
            (_REFERENCE.search(t) and re.search('展开|改|补充|细化|解释|讲|说|为什么|怎么|呢|优化|分析|总结|压缩', t))):
        return 'followup'

    # Require a requested deliverable or substantial reasoning. Neither length
    # alone, screen words alone nor an active session changes ordinary chat.
    plan = _PLAN.search(t)
    analyze = _ANALYZE.search(t)
    synth = _SYNTHESIZE.search(t)
    skill = _SKILL.match(t)
    substantial = (
        (plan and _PRODUCE.search(t) and len(t) >= 6)
        or (analyze and len(t) >= 6 and (_DEPTH.search(t) or synth or len(t) >= 15
                                          or (visual and re.search('错误|报错|异常|故障', t))))
        or (synth and (len(t) >= 22 or _DEPTH.search(t)))
        or (skill and (analyze or synth or plan))
    )
    if not substantial:
        return ''
    return 'visual' if visual else 'analysis'

def dialogue(text):
    """Spoken followups with or without a recent local turn."""
    raw=unicodedata.normalize('NFKC',text).casefold()
    t=re.sub(r'[\s,。!?、:;“”「」‘’·…]','',raw)
    if not t or _PRIVATE.search(t) or _SCREEN.search(t) or _ENGLISH_COMMAND.search(raw):return False
    if re.search(r'在哪里|在哪儿?$|指出|圈出|标记|按钮|控件|桌面|细分|缩放|选中|显示位置|^[一二三四五六七八九十0-9]+号',t):return False
    if _LOCAL.search(t.replace('是什么','是啥').replace('什么是','啥是')):return False
    return bool(_FOLLOW.fullmatch(t) or re.search(
        r'什么|为啥|为什么|怎么样|多少|(?:代号|暗号|昵称|名字|颜色)(?:为|是|叫)|^(?:我觉得|我喜欢|我想要|我的想法|我认为|我选|就用|帮我写|再来|换个|那就|能否|能不能|可不可以|麻烦你说)|我说的是|哪[个里些种天]|谁|如何|[吗呢呀]$|^(刚才|刚刚|之前|上面|前面|再说|接着|继续|改成|换成|解释|翻译|帮我想|把.{0,20}(?:回答|答案|这段|那段|内容).{0,5}(?:改|写|说|缩|翻译))',t)
        or re.fullmatch(r'[\d.]+[+*×÷/-][\d.]+',t))
