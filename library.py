"""Independent index for the desktop edition. Never opens the web edition for writing."""
from pathlib import Path
import datetime as dt
import hashlib, json, os, sqlite3, shutil, tempfile, threading
from PIL import Image, ImageOps
import photo_metadata
from jobs import Jobs

def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def part(s):
    if not isinstance(s,str) or not s or photo_metadata.safe_folder_part(s)!=s or Path(s).is_reserved():
        raise ValueError('目录名称无效或超过 40 字')
    return s

def category(name):
    parts=name.split('/')
    if len(parts)>12:
        raise ValueError('分类层级过多')
    return '/'.join(map(part,parts))

def transfer(src,dst,h):
    if src.is_symlink() or not src.is_file() or digest(src)!=h:
        raise ValueError('原图失联或内容已改变')
    if dst.exists() or dst.is_symlink():
        raise FileExistsError(dst)
    # Windows rename fails on conflicts. Never replace an existing file.
    if src.stat().st_dev==dst.parent.stat().st_dev:
        src.rename(dst)
        return
    fd,t=tempfile.mkstemp(dir=dst.parent,suffix='.partial')
    os.close(fd)
    tmp=Path(t)
    try:
        shutil.copy2(src,tmp)
        with tmp.open('r+b') as f:
            os.fsync(f.fileno())
        if digest(tmp)!=h:
            raise ValueError('复制校验失败')
        tmp.rename(dst)
        if digest(dst)!=h or digest(src)!=h:
            raise ValueError('文件已变动，请检查两处文件')
        src.unlink()
    finally:
        tmp.unlink(missing_ok=True)

class Library(Jobs):
    def __init__(self,root):
        self.cache=root/'thumbs'
        self.cache.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock()
        self.db=sqlite3.connect(root/'library.db',check_same_thread=False,isolation_level=None)
        self.db.row_factory=sqlite3.Row
        columns={r['name'] for r in self.rows('pragma table_info(log)')}
        needs_details='caption' not in {r['name'] for r in self.rows('pragma table_info(edits)')}
        if columns and (needs_details or 'batch' not in columns or 'origin' not in {r['name'] for r in self.rows('pragma table_info(items)')}):
            # A verified SQLite snapshot also includes committed WAL changes.
            backup=root/('library-before-3.db' if 'batch' not in columns else 'library-before-task-log.db')
            if needs_details and 'batch' in columns and 'origin' in {r['name'] for r in self.rows('pragma table_info(items)')}:
                backup=root/'library-before-details.db'
            if not backup.exists():
                with tempfile.TemporaryDirectory(dir=root) as td:
                    tmp=Path(td)/'index.db'
                    other=sqlite3.connect(tmp)
                    try:
                        self.db.backup(other)
                        if other.execute('pragma quick_check').fetchone()[0]!='ok':
                            raise ValueError('旧图库校验失败，已停止升级')
                    finally:other.close()
                    tmp.rename(backup)
        # Each committed file intent must survive failure, including on removable disks.
        if not str(root).startswith('\\\\'):
            try:self.sql('pragma journal_mode=wal').fetchone()
            except sqlite3.OperationalError:pass
        self.sql('pragma synchronous=full')
        self.db.executescript("""
        create table if not exists edits(pid integer primary key,album text default '',trash int default 0);
        create table if not exists features(h text,kind text,vec blob,primary key(h,kind));
        create table if not exists decisions(pid integer primary key,points integer,reason text);
        create table if not exists colors(h text primary key,hue int,swatches text);
        create table if not exists photos(
          id integer primary key,path text unique collate nocase,h text,source text,taken text,
          size text,cat text default '',suggest text default '',descr text default '',
          tags text default '',manual text default '',model text default '',fav integer default 0,
          state text default '未识别',note text default '', locked integer default 0);
        create index if not exists hashes on photos(h);
        create table if not exists cats(name text primary key collate nocase);
        create table if not exists duplicate_states(pid integer primary key,state text);
        create table if not exists move_prior(op integer primary key,state text,suggest text,note text);
        create table if not exists log(id integer primary key,pid integer,src text,dst text,h text,
          before text,after text,status text,stamp text default (datetime('now','localtime')));
        """)
        self.sql('create index if not exists log_photo on log(pid)')
        self.init_jobs()
        from catalog_details import init_details
        init_details(self)
        # Repair earlier libraries where an inactive record could block the last usable file.
        with self.lock,self.db:
            self.sql('begin')
            self.sync_duplicates()

    def sync_duplicates(self,ids=None):
        """One writable original per active hash. Call inside the caller's transaction."""
        if ids is None:
            groups=self.rows("""select h from photos where locked=0 group by h
                having count(*)>1 or max(state='重复')""")
            hashes={r['h'] for r in groups}
        else:
            hashes={self.rows('select h from photos where id=?',i)[0]['h'] for i in ids}
        for h in hashes:
            active=self.rows("""select p.id,p.state,p.cat,p.suggest,p.tags,p.descr,p.model,d.state prior
                from photos p left join edits e on e.pid=p.id left join duplicate_states d on d.pid=p.id
                where h=? and locked=0 and coalesce(e.trash,0)=0
                order by (p.cat<>'') desc,(p.suggest<>'') desc,(p.model<>'' or p.descr<>'' or p.tags<>'') desc,p.id""",h)
            for j,r in enumerate(active):
                if j==0 and r['state']=='重复':
                    state=r['prior'] or ('待确认' if r['suggest'] else '已整理' if r['cat'] else
                                         '已识别' if r['tags'] or r['descr'] or r['model'] else '未识别')
                    self.sql('update photos set state=? where id=?',state,r['id'])
                    self.sql('delete from duplicate_states where pid=?',r['id'])
                elif j and r['state']!='重复':
                    self.sql('insert or replace into duplicate_states values(?,?)',r['id'],r['state'])
                    self.sql("update photos set state='重复' where id=?",r['id'])

    def sql(self,q,*params):
        with self.lock:
            return self.db.execute(q,params)

    def rows(self,q,*params):
        with self.lock:
            return [dict(r) for r in self.sql(q,*params)]

    def photo(self,i):
        return self.rows('select * from photos where id=?',i)[0]

    def explanation(self,i):
        rows=self.rows('select * from decisions where pid=?',i)
        if rows and '九类' in rows[0]['reason']:return rows[0]['reason']
        return f"上次匹配 {rows[0]['points']} 分 · {rows[0]['reason']}" if rows else ''

    def cats(self):
        return [r['name'] for r in self.rows('select name from cats order by name')]

    def addcat(self,c):
        a=category(c).split('/')
        for k in range(len(a)):
            self.sql('insert or ignore into cats values(?)','/'.join(a[:k+1]))

    def relink(self,old,new):
        matched=0
        root=new.resolve(strict=True)
        for r in self.rows('select id,path,h from photos where locked=0 and id not in (select pid from edits where trash=2)'):
            src=Path(r['path'])
            if not src.is_relative_to(old) or src.exists():continue
            dst=root/src.relative_to(old)
            if dst.is_symlink() or not dst.is_file() or not dst.resolve().is_relative_to(root):continue
            if digest(dst)!=r['h']:continue
            matched+=self.sql('update or ignore photos set path=? where id=? and path=?',str(dst.resolve()),r['id'],r['path']).rowcount
        return f'重连成功 {matched} 张，原图未移动'

    def add(self,p,old=None):
        if p.is_symlink():
            raise ValueError('跳过符号链接')
        p=p.resolve(strict=True)
        same=self.rows('select * from photos where path=?',str(p))
        if same:
            if same[0]['h']!=digest(p):
                raise ValueError('已有路径内容已改变，请核对')
            with self.lock,self.db:
                self.sql('begin')
                if self.sql('update edits set trash=0 where pid=? and trash=2',same[0]['id']).rowcount:
                    self.sync_duplicates([same[0]['id']])
            return None
        data=p.read_bytes()
        h=hashlib.sha256(data).hexdigest()
        meta=photo_metadata.extract_meta(data)
        taken=meta.get('taken') or dt.date.fromtimestamp(p.stat().st_mtime).isoformat()
        source=photo_metadata.safe_folder_part(photo_metadata.source_label(old['name'] if old else p.name,meta),'本机')
        thumb=self.cache/(h+'.jpg')
        with Image.open(p) as im:
            im=ImageOps.exif_transpose(im)
            size='%d × %d'%im.size
            im.thumbnail((480,480))
            im.convert('RGB').save(thumb,quality=86)
        dup=self.rows("""select 1 from photos p left join edits e on e.pid=p.id where h=? and locked=0
            and coalesce(e.trash,0)=0 and state!='重复' limit 1""",h)
        i=self.sql('insert into photos(path,h,source,taken,size,state,locked) values(?,?,?,?,?,?,?)',
            str(p),h,source,taken,size,'重复' if dup else '未识别',int(bool(old))).lastrowid
        if old:
            from catalog_details import record
            record(self,{'id':i,'h':h},json.loads(old['ai_tags']),old['ai_description'],'旧版图库','旧版九类')
            self.sql("update photos set descr=?,tags=?,manual=?,note=?,state='旧版只读' where id=?",
                old['ai_description'],' '.join(json.loads(old['ai_tags'])),
                ' '.join(json.loads(old['tags'])),old['name']+' '+old['categories'],i)
        return i

    def legacy(self,db):
        folder=(db.parent/'photos').resolve()
        with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as other:
            other.row_factory=sqlite3.Row
            for r in other.execute('select * from photos'):
                p=(folder/r['stored']).resolve()
                if p.parent==folder:
                    yield p,dict(r)

    def finish(self,op):
        with self.lock:
            self.sql('begin')
            try:
                prior=self.rows('select * from move_prior where op=?',op['reverses'])
                state,suggest,note=('已整理' if op['after'] else '已撤销'),'',''
                if prior:
                    state,suggest,note=(prior[0][k] for k in ('state','suggest','note'))
                self.sql("update photos set path=?,cat=?,state=?,suggest=?,note=? where id=?",
                    op['dst'],op['after'],state,suggest,note,op['pid'])
                if op['reverses']:
                    self.sql("update log set status='已撤销' where id=?",op['reverses'])
                self.sql("update log set status=? where id=?",'已恢复' if op['reverses'] else '完成',op['id'])
                self.complete_item(op)
                self.sql('commit')
            except Exception:
                self.sql('rollback')
                raise

    def record(self,r,dst,c,reverses=None):
        if dst.exists() or dst.is_symlink():raise FileExistsError('目标位置已有文件：'+str(dst))
        if self.rows("select id from photos where path=? and id<>?",str(dst),r['id']):
            raise ValueError('目标路径已登记在其他照片名下，请核对')
        with self.lock,self.db:
            self.sql('begin')
            opid=self.sql("""insert into log(pid,src,dst,h,before,after,status,batch,reverses)
                 values(?,?,?,?,?,?,'执行中',?,?)""",r['id'],r['path'],str(dst),r['h'],r['cat'],c,
                 getattr(self.context,'job',None),reverses).lastrowid
            if not reverses:
                self.sql('insert into move_prior values(?,?,?,?)',opid,r['state'],r['suggest'],r['note'])
        op=self.rows('select * from log where id=?',opid)[0]
        try:
            transfer(Path(r['path']),dst,r['h'])
        except Exception:
            self.reconcile(op)
            raise
        self.finish(op)

    def move(self,i,c,root,copy=False):
        r=self.photo(i)
        if self.rows("select 1 from recycling where pid=?",i) or self.rows(
                "select 1 from log where pid=? and (status like '%核对%' or status in ('执行中','复制中'))",i):
            raise ValueError('照片有未完成的文件操作，请先核对整理记录')
        if self.rows("select pid from edits where pid=? and trash<>0",i):
            raise ValueError('待删照片不会移动')
        if self.rows("select pid from edits where pid=? and protected=1",i):
            raise ValueError('此照片的分类已锁定，请先解除锁定')
        if r['locked'] or r['state']=='重复' or c not in self.cats():
            raise ValueError('仅可整理已确认分类下的非重复原图')
        if not root or not Path(root).is_absolute():
            raise ValueError('请先设置整理目录')
        root=Path(root).resolve(strict=True)
        folder=root
        for s in (part(r['source']),category(c).rsplit('/',1)[-1]):
            folder/=s
            if not folder.resolve().is_relative_to(root):
                raise ValueError('目标超出整理目录')
            folder.mkdir(exist_ok=True)
        src=Path(r['path'])
        from photo_files import checked
        checked(src,r['h'])
        dst=folder/src.name
        for n in range(6,67,2):
            if dst.is_symlink() or dst.resolve()!=dst:
                raise ValueError('目标包含链接，未操作')
            if not dst.exists():break
            if src==dst or digest(dst)==r['h']:
                reason='原图已在目标位置，保留原图' if src==dst else '目标已存在相同照片，保留原图'
                job=getattr(self.context,'job',None)
                if job is not None:
                    self.sql("update items set status='跳过',error=? where job=? and pid=? and status='等待'",
                             reason+' · '+str(dst),job,i)
                return reason
            dst=folder/f"{src.stem}_{r['h'][:n]}{src.suffix}"
        else:
            raise FileExistsError('目标名称冲突')
        if copy:
            from photo_files import copy_photo
            return copy_photo(self,r,dst,c)
        self.record(r,dst,c)

    def undo(self,op):
        op=self.rows('select * from log where id=?',op['id'])[0]
        r=self.photo(op['pid'])
        if self.rows("select 1 from recycling where pid=?",r['id']):
            raise ValueError('请先核对中断的回收操作')
        if r['locked'] or self.rows('select 1 from edits where pid=? and trash<>0',r['id']):
            raise ValueError('请先恢复原图并确认可写')
        if self.rows("select 1 from log where pid=? and id>? and status='完成'",r['id'],op['id']):
            raise ValueError('请先撤销该照片较新的整理记录')
        if self.rows("select id from log where pid=? and status like '%核对%'",op['pid']):
            raise ValueError('请先在整理记录中重新核对路径')
        copy=self.rows('select * from copies where op=?',op['id'])
        if copy:
            from photo_files import undo_copy
            return undo_copy(self,op,r,copy[0])
        if op['status']!='完成' or r['path']!=op['dst'] or r['h']!=op['h']:
            raise ValueError('记录与现有路径不符')
        target=Path(op['src'])
        if target.resolve()!=target or not target.parent.is_dir():
            raise ValueError('原始目录已变化或不可用，请先确认路径')
        self.record(r,target,op['before'],op['id'])
