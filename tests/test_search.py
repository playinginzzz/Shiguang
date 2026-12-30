"""Natural-language searches must match catalogue metadata without reading photos."""
from datetime import date
import unittest
from unittest.mock import patch
from photo_search import parse,matches,offline
import vision

TODAY=date(2026,12,29)

class SearchTests(unittest.TestCase):
    def test_screen_evidence(self):
        q=offline('找普通软件截图，排除游戏截图',TODAY)
        yes=['一个名为 Orbit Desk 的窗口，含菜单栏和工具栏','编程开发环境中间是编辑器，左侧有文件窗口',
             '一张软件的截图，右边有按钮','系统设置页面有隐私选项','AI 助手的对话框，有输入框',
             '应用程序的界面设计稿','前景是项目管理软件窗口，背景是游戏画面',
             '背景里有游戏角色，主要内容是聊天应用','聊天界面，游戏画面作为壁纸']
        no=['游戏实况，右侧聊天窗口','游戏角色的装备栏和软件界面','游戏中的设置页面',
            '游戏画面，背景是聊天窗口','前景是战斗界面，背景显示软件截图',
            '一幅人物对话的漫画','AI 主题书籍','界面中有一个按钮','模糊的照片','游戏背景音乐设置页面']
        for text in yes+no:
            r=dict(path='x.png',taken='',descr=text,suggest='游戏截图')
            self.assertEqual(matches(r,q),text in yes,text)

    def test_no_invented_object(self):
        row=dict(path='x.png',taken='',descr='一家餐馆的广告，桌上有汤',tags='美食')
        query=parse('帮我找有披萨的照片',lambda _:{'terms':['美食']},TODAY)
        for q in [query,('','9999',['披萨'])]:
            self.assertFalse(matches(row,q))
            self.assertTrue(matches(dict(row,manual='披萨'),q))

    def test_broad_legacy_ui(self):
        row=dict(path='x.png',taken='2026-12-29',suggest='游戏截图',state='待确认')
        query=parse('找普通的软件截图，不要游戏截图',lambda _:dict(terms=['普通','截图']),TODAY)
        for text in ['聊天界面中的消息','软件界面显示项目进度','代码编辑器显示文件','AI 对话界面']:
            self.assertTrue(matches(dict(row,descr=text),query))
        for text in ['游戏实况，聊天界面','聊天窗口和技能栏','游戏界面','山景']:
            self.assertFalse(matches(dict(row,descr=text),query))
        self.assertTrue(matches(dict(row,descr='聊天界面'),('','9999',['游戏截图'])))

    def test_groups(self):
        from photo_search import is_request
        for phrase in ['找（猫或狗）和（海边或草地），不要人物','猫或者狗的海边照片，不要人物','海边和（猫或狗），排除人物','找海边有猫或狗，排除人物']:
            self.assertTrue(is_request(phrase))
            q=offline(phrase,TODAY)
            for text,ok in [('海边的猫',True),('海边的狗',True),('狗',False),('海边',False),('海边的女孩和狗',False)]:
                self.assertEqual(matches(dict(path='a',taken='',descr=text),q),ok,(phrase,text,q))
        self.assertFalse(is_request('照片(2).png'))
        self.assertFalse(is_request('IMG_23.png'))
        self.assertEqual(offline('不要游戏截图，排除人物',TODAY)[3],['游戏截图','人物'])
    def test_calendar(self):
        for q,start,end in [
            ('2024年二月','2024-02-01','2024-02-29'),
            ('去年九月份的照片','2025-09-01','2025-09-30'),
            ('去年9月1日到10月2日','2025-09-01','2025-10-02'),
            ('前天的照片','2026-12-27','2026-12-27'),
            ('上周','2026-12-21','2026-12-27'),
            ('过去7天','2026-12-23','2026-12-29'),
            ('今年夏天','2026-06-01','2026-08-31'),
            ('2025-12-28至2026-01-03','2025-12-28','2026-01-03')]:
            with self.subTest(q=q):self.assertEqual(offline(q,TODAY)[:3],(start,end,[]))
        for q in ('2025年2月29日','2026年13月','2026年6月4日到3月1日','2025年1月0日'):
            with self.assertRaises(ValueError):offline(q,TODAY)

    def test_compound(self):
        q='帮我找去年 9 月份我收藏的山上的风景，排除人物和截图'
        expected=('2025-09-01','2025-09-30',['山脉','风景'],['人物','截图'],False,True)
        self.assertEqual(offline(q,TODAY),expected)
        self.assertEqual(parse(q,lambda _:{'terms':['山上的风景'],'exclude':['人物','截图']},TODAY),expected)
        r=dict(path='D:/人物/a.jpg',taken='2025-09-30 12:32',caption='湖畔远山笼罩在薄雾中',fav=1)
        self.assertTrue(matches(r,expected))
        self.assertFalse(matches(dict(r,manual='合影'),expected))
        self.assertFalse(matches(dict(r,fav=0),expected))
        self.assertFalse(matches(dict(r,taken='2025-10-01'),expected))

    def test_exclude_and_aliases(self):
        r=dict(path='a.jpg',taken='2026-12-05',source='Canon EOS',descr='沙滩上的夕阳')
        for q in ('没有人的海边日落','海边日落不要人物','海边没有人'):
            result=offline(q,TODAY)
            self.assertTrue(matches(r,result),q)
            self.assertFalse(matches(dict(r,tags='行人'),result))
        self.assertTrue(matches(r,offline('今年十二月用佳能拍的照片',TODAY)))
        self.assertTrue(matches(r,offline('落日或者森林',TODAY)))
        self.assertFalse(matches(r,offline('猫或狗',TODAY)))

    def test_fallback(self):
        with patch('vision.preflight',side_effect=vision.Offline('服务未启动')):
            result,by=vision.query_photos({},'猫或者狗')
            self.assertIn('本地',by)
            self.assertEqual(result[2:],(['猫','狗'],[],True,False))

    def test_software_screenshots_and_game_exclusion(self):
        q='找普通的软件截图，不要游戏截图'
        expected=('','9999',['软件截图'],['游戏截图'],False,False)
        self.assertEqual(offline(q,TODAY),expected)
        self.assertEqual(parse(q,lambda _:{'terms':['应用截图','游戏画面']},TODAY),expected)
        row=dict(path='image.png',taken='2026-12-29')
        ordinary=dict(row,descr='聊天界面显示几条消息',suggest='其他',state='待确认')
        games=(dict(row,descr='聊天界面，左下角有对话窗口',suggest='游戏截图/多人'),
               dict(row,descr='游戏界面显示角色菜单和聊天窗口'))
        for query in (expected,offline('软件截图',TODAY)):
            self.assertTrue(matches(ordinary,query))
            self.assertTrue(matches(dict(row,tags='代码编辑器界面'),query))
            for game in games:self.assertFalse(matches(game,query))
            self.assertFalse(matches(dict(row,descr='一本打开的编程书'),query))
            self.assertFalse(matches(dict(row,path='软件截图.png',descr='一本书'),query))
        self.assertTrue(matches(ordinary,offline('不要游戏截图',TODAY)))
        self.assertFalse(matches(games[0],offline('不要游戏截图',TODAY)))
        self.assertFalse(matches(ordinary,('','9999',['软件截图'])))
        self.assertTrue(matches(ordinary,('','9999',['聊天界面'])))

    def test_user_terms_do_not_include_parent_directory(self):
        r=dict(path='D:/风景/IMG.jpg',taken='2026-12-29')
        self.assertFalse(matches(r,offline('风景')))
        self.assertTrue(matches(r,('','9999',['风景'])))
