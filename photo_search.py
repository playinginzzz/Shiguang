"""Interpret photo queries using existing descriptions, tags, dates and metadata only."""
from datetime import date
import re
from search_dates import dates,TOKEN

NEGATIVE=re.compile(r'(?:不想要|不要包含|不包含|不含有|不含|不要有|不要|没有|排除|去掉|不带|不包括|无人物|无人)')
JOIN=re.compile(r'(?:或者|或是|以及|还有|并且|同时|含有|包括|[、，,；;。？！?!或和与及])')
FILLERS=re.compile(r'^(?:帮我|给我|请|帮忙|找(?:一找|到|一下|出)?|搜(?:索|一下)?|查找|看看|显示|筛选|选择|挑出|我要|我想看|所有|全部|那些|这些|我|的|用|在|有|是|包含|带有|照片里|画面中)+')
END=re.compile(r'(?:拍摄的?|拍的|拍到的|照片|相片|图像|图片|相册|标签|拍摄|之前|之后|以前|以后|的|里|过)+$')
GENERAL={'','全部','所有','收藏','我的收藏','照片','标签','画面','图','拍摄','拍','找','到','至','之间'}
SPLIT={'海边日落':('海边','日落'),'海边落日':('海边','日落'),'山上的风景':('山脉','风景'),
       '山景':('山脉',),'山上风景':('山脉','风景'),'人':('人物',),'人像':('人物',),
       '游戏画面':('游戏截图',),'游戏界面':('游戏截图',),'游戏场景':('游戏截图',),
       '普通的软件截图':('软件截图',),'普通软件截图':('软件截图',),
       '普通软件':('软件截图',),'应用截图':('软件截图',),
       '应用程序截图':('软件截图',),'软件截屏':('软件截图',),
       '软件界面':('软件截图',),'应用界面':('软件截图',),'无人':('人物',)}
ALIASES={
    '人物':('人物','人像','人群','男孩','女孩','女人','男人','男生','女生','男性','女性','小孩','儿童','孩子','真人','行人','合影','肖像','自拍','人们'),
    '山脉':('群山','雪山','山峦','山脉','远山','山峰','高山','山谷','山林','山顶','山景','山丘','山坡','山地'),
    '海边':('海边','海滩','沙滩','海岸','海面','大海','海景','海滨'),
    '风景':('风景','自然景观','自然风光','景色','山水','湖泊','山峰','雪山','群山','海滩','海岸','远山','日出','森林','海景'),
    '狗':('狗','犬只','小犬','柴犬','幼犬','金毛','柯基'),
    '动物':('动物','宠物','猫咪','小狗','幼犬','狗狗','飞鸟','鸟类','金鱼'),
    '湖泊':('湖泊','湖面','湖水','湖畔','湖边','湖岸'),
    '日落':('日落','夕阳','黄昏','晚霞','暮色'),
    '游戏截图':('游戏截图','游戏画面','游戏界面','游戏场景'),
    '截图':('截图','截屏','屏幕快照','screenshot','游戏画面','游戏界面'),
    '建筑':('建筑','房屋','大楼','高楼','楼房','桥梁','寺庙','楼宇'),
}
SOFTWARE_UI=('软件截图','应用截图','应用程序截图','软件截屏','软件界面','应用界面','应用程序界面',
             '聊天界面','对话界面','聊天窗口','办公界面','编辑器界面','文件管理界面',
             '文件管理器界面','浏览器界面','控制台界面','设置窗口','聊天记录','代码编辑器',
             '项目管理界面','聊天软件','办公软件','聊天应用','对话窗口','桌面应用')
GAMEPLAY=('游戏实况','游戏内','游戏中的','游戏大厅','游戏对战','游戏角色','游戏装备','装备栏','技能栏','血条','战斗界面','玩家聊天')
UI_SURFACE=re.compile(r'界面|窗口|页面|面板|截图|截屏|菜单栏|工具栏|侧边栏|选项卡|输入框|导航栏|按钮|聊天记录|用户界面|\bui\b')
APP_PURPOSE=re.compile(r'应用程序|软件|客户端|聊天|对话|即时通讯|消息列表|聊天记录|会话列表|助手|人工智能|浏览器|网页|办公|邮件|项目管理|任务管理|文件管理|编程|代码|开发环境|开发工具|编辑器|命令行|控制台|终端|设计工具|界面设计|系统设置|应用设置|设置页|设置面板|偏好设置|隐私设置|程序(?:运行|窗口|界面|截图|设计)|设置页面|界面布局|系统偏好|\b(?:ide|app|ai|chat)\b')
NAMED_WINDOW=re.compile(r'(?:名为|名称为|标题为|打开了|正在使用|正在运行)[「“"《]?[a-z0-9一-龥 ._+-]{2,30}[」”"》]?(?:的)?(?:应用|程序|客户端|软件|窗口)|[a-z][a-z0-9 ._+-]{1,28}(?:的)?(?:窗口|应用程序|客户端)')
GAME_UI=re.compile(r'游戏(?:背景音乐|画面|截图|界面|场景|设置|菜单|对话|聊天|战斗|实况|玩法|大厅|装备|玩家|中|内)|玩家(?:角色|等级|队伍|技能)|角色(?:属性|装备|等级)|小地图|战斗技能|生命值|任务追踪|队伍配置')
BACKDROP=re.compile(r'(?:背景(?:图|中|里|上)?|壁纸|底图)(?:为|是|显示|可见|采用|有|放着|使用|包含|则是)?[^，。；,;]*|[^，。；,;]*(?:作为|用作|充当)(?:桌面)?(?:背景|壁纸)')
FOREGROUND=re.compile(r'(?:前景(?:中)?|最前方|主体|主要内容|主窗口|画面中央)(?:是|为|显示|有|打开了|展示了)?')

def screen_subject(row):
    """Return the strongest documented UI purpose. Never modify the stored category."""
    description=normalize('，'.join(row.get(k) or '' for k in ('caption','descr')))
    tags=normalize(' '.join(row.get(k) or '' for k in ('tags','manual')))
    def evidence(text):
        game=GAME_UI.search(text) or any(v in text for v in GAMEPLAY)
        app=(any(v in text for v in SOFTWARE_UI) or NAMED_WINDOW.search(text) or
             (UI_SURFACE.search(text) and APP_PURPOSE.search(text)))
        return '游戏截图' if game else '软件截图' if app else ''
    def foreground(text):
        def remove(match):
            clause=match.group()
            return '' if '游戏' in clause or evidence(clause) else clause
        return BACKDROP.sub(remove,text.replace('游戏背景音乐','游戏菜单音乐'))
    layers=FOREGROUND.split(description)
    visible='，'.join(foreground(part) for part in layers)
    if len(layers)>1:
        focus=evidence(foreground(layers[-1]).split('，')[0])
        if focus:return focus
    if any('游戏截图/' in (row.get(k) or '') for k in ('album','cat','suggest')):
        return '游戏截图'
    subject=evidence(visible)
    if visible!=description and subject:return subject
    if subject=='游戏截图':return subject
    if subject=='软件截图' and evidence(tags.replace('游戏截图',''))!='游戏截图':
        return subject
    return evidence(visible+' '+tags)
REPLACE=(('落日','日落'),('佳能','canon'),('尼康','nikon'),('索尼','sony'),('苹果手机','iphone'),('富士相机','fujifilm'))

def is_request(text):
    """Hold the gallery while a sentence is being composed. Filenames stay literal."""
    if re.fullmatch(r'[\w.()（） -]+\.[a-zA-Z0-9]{2,5}',text) and not NEGATIVE.search(text):
        return False
    return bool(re.match(r'^(?:帮我|给我|我想|我要|请|帮忙|找|搜|查找|看看|显示|筛选|挑出)',text)
                or NEGATIVE.search(text) or re.search(r'[一-龥]的[一-龥]|的(?:照片|相片|图片|图像|截图)|[，。？！、或（）()]|并且|同时|带有|包含|拍摄的|里有|画面中|以及|.[和与].|[一-龥]有[一-龥]',text)
                or (TOKEN.search(text) and re.search('[年月周季天日]',text)))

def normalize(text):
    text=text.casefold()
    for a,b in REPLACE:text=text.replace(a,b)
    return text

def _terms(values):
    if not isinstance(values,list) or not all(isinstance(t,str) for t in values):raise ValueError('无法解析搜索词')
    out=[]
    for value in values:
        text=TOKEN.sub(' ',value.replace('月份','月'))
        text=re.sub(r'(?:我的)?(?:已经|已)?收藏(?:过)?的?|标为喜欢的?', ' ',text)
        for v in JOIN.split(text):
            for word in re.split(r'拍摄的?|拍的|的照片|\s+',v):
                w=END.sub('',FILLERS.sub('',word.strip()))
                if w in GENERAL:continue
                if w in SPLIT:out.extend(SPLIT[w])
                else:
                    for part in w.split('的'):
                        if part not in GENERAL:out.append(part)
    return list(dict.fromkeys(out))

def grouped(text):
    """Explicit conjunction of alternative sets, e.g. (猫或狗)和(草地或沙滩)."""
    if '或' not in text:return None
    text=text.replace('（','(').replace('）',')')
    if text.count('(')!=text.count(')'):raise ValueError('搜索条件中的括号未配对')
    text=re.sub(r'\)\s*(?:的)?\s*(?=\(|[\u4e00-\u9fff])',')和',text)
    # A shared scene qualifies all alternatives: 猫或狗的海边照片.
    text=re.sub(r'(?<=.)的(?=[^或()]+$)',lambda m:'和' if '或' in text[:m.start()] else '的',text)
    text=re.sub(r'(?<=[一-龥])(?:里有|上有|有)(?=[^和与，,()]+或)', '和',FILLERS.sub('',text))
    pieces=re.split(r'并且|同时|以及|[和与，,()]',text)
    parts=[]
    for piece in pieces:
        words=_terms([piece])
        if '或' in piece and len(words)>1:parts.append(tuple(words))
        else:parts.extend(words)
    if len(parts)>1 and any(isinstance(p,tuple) for p in parts):return parts

def interpret(q,result,today):
    if not isinstance(result,dict):raise ValueError('无法解析查询')
    plain=TOKEN.sub(' ',q.replace('月份','月'))
    negative=NEGATIVE.search(plain)
    before=plain if not negative else plain[:negative.start()]
    after='' if not negative else plain[negative.end():]
    if negative and negative[0].startswith('无人'):after='人物 '+after
    if negative and '的' in after and not _terms([before]):
        subject,other=after.split('的',1)
        after=subject
        before+=' '+other
    lex=_terms([before])
    terms=_terms(result.get('terms',[]))
    exclude=_terms(result.get('exclude',[]))
    if negative:
        exact=_terms([NEGATIVE.sub(' ',after)])
        if exact:exclude=exact
        terms=[t for t in terms if t not in exclude]
    if not terms:terms=[t for t in lex if t not in exclude]
    # Keep a literal object in a simple request even if the model substitutes a
    # related category or a brand. A missing observation cannot establish a match.
    if len(lex)==1 and len(lex[0])<=6 and not re.search('拍|月份|收藏|相机|手机',before):
        terms=lex
    if '软件截图' in lex:terms=lex
    if negative and not lex:terms=[]
    if re.search('或',before) and len(lex)>1:terms=lex
    if '山上的风景' in before or '山上风景' in before:
        terms=[t for t in terms if t not in ('山','山上','风景','山脉')]+['山脉','风景']
    start,end=dates(q,result,today)
    fav=bool(re.search('收藏|标为喜欢',before))
    if not (terms or exclude or fav or start or end!='9999') and q not in ('全部照片','所有照片'):
        raise ValueError('未识别出检索条件，请换个说法')
    groups=grouped(before)
    return start,end,groups or terms,exclude,'或' in before and not groups,fav

def parse(q,infer,today=None):
    today=today or date.today()
    prompt=(f'今天是{today}。只输出 JSON 对象，start 和 end 是包含边界的 YYYY-MM-DD 日期，无时间限制则均为空字符串。'
            'terms 是必须出现的画面内容、设备名、标签的短词数组。排除词放在 exclude 数组。'
            '不要添加同义词，不要把时间、收藏、照片、标签、拍摄当关键词。'
            '例：海边日落拆为海边和日落。山上的风景拆为山脉和风景。没有人表示 exclude 含人物。用户查询：'+q)
    return interpret(q,infer(prompt),today)

def offline(q,today=None):
    return interpret(q,{},today or date.today())

def matches(r,query):
    start,end,terms,*extra=query
    if not start<=(r['taken'] or '')[:10]<=end:return False
    exclude,either,fav=extra or ([],False,False)
    if fav and not r['fav']:return False
    if not terms and not exclude:return True
    fields=('album','tags','descr','cat','suggest','manual','source','taken','note')
    path=r['path'].replace('\\','/').split('/')[-1] if extra else r['path']
    text=normalize(' '.join([path,r.get('caption') or '',*[r.get(x) or '' for x in fields]]))
    def found(term):
        if isinstance(term,tuple):return any(found(part) for part in term)
        needle=normalize(term)
        if extra and needle in ('软件截图','游戏截图'):
            subject=screen_subject(r)
            if subject:return subject==needle
            if needle=='软件截图':return False
        if needle in text:return True
        return bool(extra) and any(v in text for v in ALIASES.get(needle,()))
    if any(found(t) for t in exclude):return False
    return not terms or (any if either else all)(found(t) for t in terms)
