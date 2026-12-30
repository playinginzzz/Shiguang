"""Optional, local-only comparison on generated visual fixtures. No catalogue inputs."""
import os,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image,ImageDraw,ImageFont

def draw_scene(kind):
    image=Image.new('RGB',(800,500),'#fcf8eb')
    d=ImageDraw.Draw(image)
    def text(x,y,s,n=22,color='#2e3440'):
        d.text((x,y),s,fill=color,font=ImageFont.truetype('arial.ttf',n))
    def rect(x,y,w,h,c,r=8):
        d.rounded_rectangle((x,y,x+w,y+h),radius=r,fill=c)
    def avatar(x,y,k):
        d.ellipse((x-k,y-k,x+k,y+k),fill='#512e4c')
        d.ellipse((x-k*.84,y-k*.55,x+k*.84,y+k),fill='#ffcb99',outline='#4e2242',width=3)
        for sign in (-1,1):
            a=x+k*.37*sign
            d.ellipse((a-k*.12,y,a+k*.12,y+k*.27),fill='#311841')
            d.ellipse((a-3,y+4,a+4,y+11),fill='white')
        d.arc((x-k*.26,y+.27*k,x+k*.26,y+.68*k),10,170,fill='#57203f',width=4)
    if kind in ('conversation','files'):
        rect(0,0,800,500,'#f2f3f6',0)
        rect(0,0,800,55,'#364359',0)
        text(24,13,'Messages' if kind=='conversation' else 'Documents',22,'white')
        text(675,14,'_      +      x',20,'white')
        rect(0,55,230,445,'white',0)
        for j,name in enumerate(('Home','Inbox','Archive','Drafts','Projects','Travel','Family')):
            rect(12,76+54*j,200,44,'#dfe9ff' if j==1 else '#f8f9fa')
            text(30,85+54*j,name)
        if kind=='conversation':
            for j,s in enumerate(('Are we meeting today?','Yes, at the station.','At four?','See you then!')):
                x=463 if j%2 else 282
                rect(x,88+j*76,268,54,'#a8efab' if j%2 else 'white')
                text(x+14,101+j*76,s,20)
            rect(250,410,510,65,'white')
            text(275,430,'Type a message...',19,'#777777')
            text(690,430,'Send',19,'#2970ef')
        else:
            for j,s in enumerate(('Readme.txt','Report.pdf','Budget.xlsx','Book.pdf','Notes.txt','Music.wav')):
                rect(265,93+58*j,25,31,'#7598be',2)
                text(315,94+58*j,s,19)
                text(630,94+58*j,f'{j+1}.3 MB',18)
                d.line((250,135+58*j,770,135+58*j),fill='#d2d4dd')
    elif kind=='poster':
        rect(0,0,800,500,'#ffe299',0)
        text(38,12,'DOUBLE BURGER',63,'#b52d20')
        text(495,110,'$ 5.99',68,'#b52d20')
        avatar(650,300,91)
        rect(46,139,430,288,'#ad5126',130)
        rect(43,112,430,190,'#f39626',102)
        for j in range(14):
            x=116+47*(j%7)
            d.ellipse((x,153+36*(j//7),x+13,161+36*(j//7)),fill='#ffefd8')
        for j,c in enumerate(('#599033','#ce2d25','#6c3021','#ffd644','#6c3021','#ed952e')):
            rect(31,231+36*j,460,42,c,18)
        text(521,411,'Order now',37,'#a02824')
    elif kind=='portrait':
        rect(0,0,800,500,'#ffe299',0)
        text(48,24,'PORTRAIT STUDY',48,'#b52d20')
        avatar(400,260,155)
        rect(82,400,210,45,'#f39626')
        text(112,409,'ARTIST',23,'white')
    elif kind=='comic':
        for j in range(2):
            x=10+398*j
            d.rectangle((x,15,x+377,480),fill=('#e9cbf4','#bdedef')[j],outline='#241c24',width=6)
            d.ellipse((x+40,32,x+325,155),fill='white',outline='#211c22',width=3)
            text(x+95,71,('Hello!','Hi there!')[j],38)
            avatar(x+192,305,130)
    elif kind=='landscape':
        rect(0,0,800,500,'#7fccea',0)
        d.ellipse((528,50,634,156),fill='#fff0ba')
        for x,y in [(60,104),(458,120),(293,40)]:
            d.polygon([(x-252,365),(x+61,y),(x+333,365)],fill='#517b8e')
            d.polygon([(x-23,y+83),(x+61,y),(x+145,y+103),(x+61,y+61)],fill='white')
        rect(0,350,800,150,'#548c72',0)
    elif kind=='cat':
        d.polygon([(170,44),(217,270),(600,270),(634,41),(492,146),(305,146)],fill='#db8831')
        d.ellipse((179,120,618,466),fill='#ed9c4d')
        for a in (300,500):
            d.ellipse((a-30,211,a+30,293),fill='#143139')
            d.ellipse((a-12,225,a+8,245),fill='white')
        for k in (-1,1):
            for j in range(3):d.line((400+k*69,340+j*13,400+k*265,320+34*j),fill='#673720',width=5)
        d.polygon([(374,310),(426,310),(400,340)],fill='#9d4445')
        for a in (360,440):d.arc((a-40,301,a+40,392),0,180,fill='#8b3c25',width=5)
    elif kind in ('battle','platform'):
        rect(0,0,800,500,'#769bd4',0)
        for j in range(8):
            x=100*j
            d.polygon([(x-120,390),(x+30,135+75*(j%3)),(x+185,390)],fill='#31647c')
        rect(0,383,800,117,'#354b40',0)
        for x,y in [(64,350),(310,265),(536,184)]:
            rect(x,y,186,31,'#ab653c',2)
            rect(x,y,186,9,'#96d544',2)
            for j in range(3):d.ellipse((x+58*j+16,y-50,x+58*j+38,y-22),fill='#ffda29',outline='#bc8213',width=3)
        avatar(156,273,26)
        rect(133,297,45,52,'#a1173f')
        rect(12,10,261,56,'#242841')
        rect(30,21,205,18,'#df3238')
        rect(30,43,156,12,'#4cbaff')
        text(320,18,'SCORE  004850',25,'white')
        text(618,18,'LEVEL  3-2',25,'white')
        if kind=='battle':
            avatar(458,175,33)
            rect(436,201,44,63,'#7f1449')
            rect(400,123,100,9,'#b32829')
            text(480,99,'-152',25,'#ffde28')
            for i,s in enumerate(('Q','W','E','R')):
                rect(473+i*76,407,66,66,'#232441')
                text(493+i*76,420,s,32,'#ffe46b')
            text(24,420,'XP   145 / 300',21,'white')
    else:raise ValueError(kind)
    return image

SCENES=('conversation','files','poster','portrait','comic','landscape','cat','battle','platform')

def run(strategy):
    import vision
    from legacy_rules import VISION_PROMPT,classify_result
    cfg=dict(engine='Ollama',model=vision.DEFAULT,autostart=True,level='大类',policy='全部审核')
    os.environ['OLLAMA_NO_CLOUD']='1'
    prompt=VISION_PROMPT
    try:
        vision.preflight(cfg)
        with tempfile.TemporaryDirectory() as temp:
            if strategy=='pipeline':
                from library import Library,digest
                from review import suggestions
                from unittest.mock import patch
                import json
                lib=Library(Path(temp)/'library')
                try:
                    paths=[]
                    for n,kind in enumerate(SCENES):
                        p=Path(temp)/str(n)/'image.png'
                        p.parent.mkdir()
                        draw_scene(kind).save(p)
                        paths.append((p,digest(p)))
                        lib.add(p)
                    ids=[(r['id'],'') for r in lib.rows('select id from photos order by id')]
                    assert len(ids)==len(paths)
                    def batch(items,do,_):
                        for item in items:do(item)
                        return 'OK'
                    def organize():
                        job=lib.enqueue('识别',ids,cfg)
                        lib.run_job(job,batch,lambda _:None,review_first=True)
                        return suggestions(lib,job)
                    rows=organize()
                    assert len(rows)==len(paths)
                    for kind,r in zip(SCENES,rows):
                        print(kind,{k:v for k,v in json.loads(r['weights']).items() if v},r['reason'],r['risk'],flush=True)
                    with patch('vision.infer',side_effect=AssertionError('unexpected inference')) as infer:
                        assert [r['suggest'] for r in organize()]==[r['suggest'] for r in rows]
                        infer.assert_not_called()
                    assert all(digest(p)==h for p,h in paths)
                    print('Reuse and file checks passed')
                finally:lib.db.close()
                return
            p=Path(temp)/'image.png'
            for kind in SCENES:
                draw_scene(kind).save(p)
                result=vision.infer(cfg,prompt,p)
                initial=classify_result(result,'')[2][0]
                print(kind,initial,result.get('labels'),result.get('description'),flush=True)
    finally:
        if vision._service and vision._service.poll() is None:
            try:vision.request('generate',{'model':vision.DEFAULT,'keep_alive':0},timeout=10)
            finally:
                vision._service.terminate()
                vision._service.wait(timeout=10)

if __name__=='__main__':run(sys.argv[1])
