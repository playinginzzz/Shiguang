"""Local visual features. Cached by content, never by source path."""
from PIL import Image
import numpy as np

def vector(lib,row):
    kind='layout-v1'
    key=row['h']
    stored=lib.rows('select vec from features where h=? and kind=?',key,kind)
    if stored:return np.frombuffer(stored[0]['vec'],dtype='<f4')
    with Image.open(lib.cache/(key+'.jpg')) as im:
        a=np.asarray(im.convert('RGB').resize((12,12),Image.Resampling.BILINEAR),dtype=np.float32)/255
        l=a.mean(axis=2)
        vec=np.concatenate([(a-.5).ravel(),(l-l.mean()).ravel(),np.diff(l,axis=1).ravel()*2,[3.]])
        vec/=np.linalg.norm(vec)
    vec=np.asarray(vec,dtype='<f4')
    if not np.isfinite(vec).all():raise ValueError('图像向量无效')
    lib.sql('insert or replace into features values(?,?,?)',key,kind,vec.tobytes())
    return vec

def clusters(matrix,threshold,stop):
    # Each member must match its own group leader. No transitive chaining.
    used=np.zeros(len(matrix),dtype=bool)
    groups=[]
    for start in range(0,len(matrix),128):
        if stop.is_set():return []
        similarities=matrix[start:start+128]@matrix.T
        for i,scores in enumerate(similarities,start):
            if used[i]:continue
            used[i]=True
            hits=np.flatnonzero((scores>=threshold)&~used)
            if len(hits):
                used[hits]=True
                groups.append([(i,1.)]+[(int(j),float(scores[j])) for j in hits[np.argsort(-scores[hits])]])
    return sorted(groups,key=len,reverse=True)

def compare(lib,pid,threshold,stop,progress):
    rows=lib.rows("""select p.id,p.h,p.path from photos p left join edits e on p.id=e.pid
        where coalesce(e.trash,0)=0 order by p.id""")
    found=[]
    vecs=[]
    skipped=0
    for i,row in enumerate(rows):
        if stop.is_set():return [],skipped
        if i%10==0:progress(i,len(rows))
        try:vec=vector(lib,row)
        except OSError:
            skipped+=1
            continue
        vecs.append(vec)
        found.append(row)
    progress(len(rows),len(rows))
    if not found:return [],skipped
    matrix=np.stack(vecs)
    if pid:
        anchor=next((i for i,r in enumerate(found) if r['id']==pid),None)
        if anchor is None:raise ValueError('参考照片缩略图不可用')
        scores=matrix@matrix[anchor]
        hits=[(int(j),float(scores[j])) for j in np.argsort(-scores) if j!=anchor and scores[j]>=threshold]
        groups=[[(anchor,1.)]+hits] if hits else []
    else:groups=clusters(matrix,threshold,stop)
    return [[(found[j],s) for j,s in group] for group in groups],skipped

