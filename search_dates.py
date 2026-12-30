"""Deterministic, inclusive date windows for Chinese photo queries."""
from calendar import monthrange
from datetime import date,timedelta
import re

CN='一 二 三 四 五 六 七 八 九 十 十一 十二'.split()
MONTH=r'(?:\d{1,2}|十一|十二|十|[一二三四五六七八九])'
YEAR=r'(?:\d{4}年|今年|去年|前年)'
TOKEN=re.compile(
    rf'\d{{4}}[-./]\d{{1,2}}(?:[-./]\d{{1,2}})?|(?:{YEAR}\s*)?{MONTH}\s*月(?:\s*\d{{1,2}}\s*[日号])?'
    rf'|(?:{YEAR}\s*)?(?:春天|春季|夏天|夏季|秋天|秋季|冬天|冬季)|{YEAR}'
    r'|(?:过去|最近|近)\s*(?:\d{1,4}|[一二三四五六七八九十])\s*(?:天|周|星期)'
    r'|昨天|今天|前天|(?:本|这|上)(?:周|星期|个月|月)')
MARKERS=re.compile(r'年|月|周|星期|季度|最近|过去|近\d|[春夏秋冬][天季]|\d{4}[-/.]')

def _number(s):
    return int(s) if s.isdigit() else CN.index(s)+1

def _month(y,m,day=None):
    return date(y,m,day if day is not None else 1),date(y,m,day if day is not None else monthrange(y,m)[1])

def _span(token,today,base_year):
    t=''.join(token.split())
    if t in ('今天','昨天','前天'):
        d=today-timedelta(days=('今天','昨天','前天').index(t))
        return d,d
    ago=re.fullmatch(r'(?:最近|过去|近)(.+?)(天|周|星期)',t)
    if ago:
        n=_number(ago[1])*(1 if ago[2]=='天' else 7)
        if not n:raise ValueError
        return today-timedelta(days=n-1),today
    if t.endswith(('周','星期')):
        d=today-timedelta(days=today.weekday()+7*(t[0]=='上'))
        return d, d+timedelta(days=6)
    if t in ('本月','这个月','这月','上个月','上月','本个月'):
        d=today.replace(day=1)-timedelta(days=int(t[0]=='上'))
        return _month(d.year,d.month)
    if re.match(r'\d{4}[-./]',t):
        return _month(*map(int,re.split('[-./]',t)))
    year=re.match(YEAR,t)
    y=base_year
    if year:
        s=year[0]
        y=int(s[:-1]) if s[0].isdigit() else today.year-('今年','去年','前年').index(s)
        t=t[len(s):]
    if not t:return date(y,1,1),date(y,12,31)
    if t[0] in '春夏秋冬':
        m='春夏秋冬'.index(t[0])*3+3
        end_m=(m+1)%12+1
        return date(y,m,1),_month(y+int(m==12),end_m)[1]
    m,_,day=t.partition('月')
    return _month(y,_number(m),int(day[:-1]) if day else None)

def dates(q,result,today):
    found=list(TOKEN.finditer(q))
    try:
        if len(found)==1:
            first,last=_span(found[0][0],today,today.year)
            if re.search('之后|以后',q):return (last+timedelta(days=1)).isoformat(),'9999'
            if re.search('之前|以前',q):return '',(first-timedelta(days=1)).isoformat()
            return first.isoformat(),last.isoformat()
        if len(found)==2 and re.search('[至到~—－-]',q[found[0].end():found[1].start()]):
            first=_span(found[0][0],today,today.year)[0]
            last=_span(found[1][0],today,first.year)[1]
            if last<first:raise ValueError
            return first.isoformat(),last.isoformat()
        if not MARKERS.search(q):return '','9999'
        start,end=result.get('start') or '',result.get('end') or '9999'
        for d in (start,end):
            if d not in ('','9999'):date.fromisoformat(d)
        if start>end:raise ValueError
        return start,end
    except (ValueError,TypeError,OverflowError) as exc:
        raise ValueError('搜索日期无效，请检查日期和起止顺序。') from exc
