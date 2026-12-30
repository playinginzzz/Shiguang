"""Persistent work items and reconciliation for the desktop library."""
import json, threading
from pathlib import Path
from task_log import TaskLog

class Jobs(TaskLog):
    def init_jobs(self):
        self.context=threading.local()
        self.db.executescript("""
        create table if not exists copies(op integer primary key,identity text,previous text);
        create table if not exists recycling(pid integer primary key,op integer,path text,h text);
        create table if not exists recognition(pid integer primary key,h text,category text);
        create table if not exists jobs(id integer primary key, kind text, settings text,
            stamp text default (datetime('now','localtime')));
        create table if not exists items(job integer,pid integer,target text,status text default '等待',
            error text default '',primary key(job,pid));
        create index if not exists item_status on items(status,job);
        create index if not exists item_photo_job on items(pid,job,status);
        """)
        self.init_task_log()
        if 'legacy' not in {r['name'] for r in self.rows('pragma table_info(recognition)')}:
            self.sql('alter table recognition add column legacy integer default 0')
        if 'weights' not in {r['name'] for r in self.rows('pragma table_info(recognition)')}:
            self.sql("alter table recognition add column weights text default '{}'")
        if 'basis' not in {r['name'] for r in self.rows('pragma table_info(recognition)')}:
            self.sql("alter table recognition add column basis text")
        columns={r['name'] for r in self.rows('pragma table_info(log)')}
        for key in ('batch','reverses'):
            if key not in columns:self.sql('alter table log add column '+key+' integer')
        self.sql('create index if not exists log_batch on log(batch,status)')
        self.sql("update items set status='待核对',error='复制中断，请检查目标' where exists(select 1 from log l where l.batch=items.job and l.pid=items.pid and l.status='复制中')")
        self.sql("update log set status='复制中断，请核对' where status='复制中'")
        for op in self.rows("select * from log where status='执行中' order by id"):
            self.reconcile(op)
        from photo_files import reconcile_recycling
        reconcile_recycling(self)

    def reconcile(self,op):
        from library import digest
        src,dst=Path(op['src']),Path(op['dst'])
        try:
            if not src.is_symlink() and not src.exists() and not dst.is_symlink() and dst.is_file() and digest(dst)==op['h']:
                self.finish(op)
                return
            if not dst.exists() and not dst.is_symlink() and src.is_file() and digest(src)==op['h']:
                self.sql("update log set status='未移动' where id=?",op['id'])
                return
        except OSError:
            pass
        with self.lock,self.db:
            self.sql('begin')
            self.sql("update log set status='中断，请核对路径' where id=?",op['id'])
            self.sql("update items set status='待核对',error='请核对移动记录中的两个路径' where job=? and pid=?",
                     op['batch'],op['pid'])

    def recheck(self):
        from photo_files import reconcile_recycling
        n=reconcile_recycling(self)
        for op in self.rows("select * from log where status like '%核对%' order by id"):
            r=self.photo(op['pid'])
            if r['path']!=op['src'] or r['h']!=op['h']:continue
            if op['status'].startswith('复制'):
                # Without the committed file identity, never claim or remove a destination.
                from photo_files import checked
                try:
                    checked(Path(op['src']),op['h'])
                    dst=Path(op['dst'])
                    if dst.exists() or dst.is_symlink():checked(dst,op['h'])
                    status='副本已保留，未接管' if dst.exists() else '未复制'
                except (ValueError,OSError):continue
                with self.lock,self.db:
                    self.sql('begin')
                    self.sql('update log set status=? where id=?',status,op['id'])
                    self.sql("update items set status='取消',error='' where job=? and pid=? and status='待核对'",op['batch'],op['pid'])
                n+=1
                continue
            self.reconcile(op)
            state=self.rows('select status from log where id=?',op['id'])[0]['status']
            if '核对' not in state:
                self.sql("update items set status='取消' where job=? and pid=? and status='待核对'",op['batch'],op['pid'])
                n+=1
        return f'已核实 {n} 条记录，存在冲突的文件仍保留原位'

    def complete_item(self,op):
        self.sql("update items set status='完成',error='' where job=? and pid=? and status in ('等待','待核对')",op['batch'],op['pid'])

    def enqueue(self,kind,pairs,cfg):
        if kind not in ('移动','复制','识别'):raise ValueError('未知任务类型')
        import vision
        settings={k:cfg[k] for k in ('model','root','autostart','only','force') if k in cfg}
        if kind=='识别':vision.migrate_settings(settings)
        with self.lock,self.db:
            self.sql('begin')
            job=self.sql('insert into jobs(kind,settings) values(?,?)',kind,json.dumps(settings)).lastrowid
            self.db.executemany("""insert or ignore into items(job,pid,target,origin,hash)
                select ?,id,?,path,h from photos where id=?""",((job,c,i) for i,c in pairs))
            if not self.rows('select 1 from items where job=? limit 1',job):raise ValueError('没有可处理的照片')
        return job

    def pending_jobs(self):
        return self.rows("""select j.id,j.stamp,j.kind,j.settings,count(*) n from jobs j
            join items t on j.id=t.job where t.status='等待' group by j.id order by j.id""")

    def dismiss(self,job):
        self.sql("update items set status='取消' where job=? and status='等待'",job)
        self.sql('delete from job_errors where job=?',job)

    def run_job(self,job,batch,progress,review_first=False,cancel=None,ui=None):
        import vision
        info=self.rows('select * from jobs where id=?',job)[0]
        cfg=json.loads(info['settings'])
        kind=info['kind']
        if kind not in ('移动','复制','识别'):raise ValueError('未知任务，未操作文件')
        self.sql('delete from job_errors where job=?',job)
        if kind=='识别':vision.migrate_settings(cfg)
        todo=self.rows("select * from items where job=? and status='等待' order by rowid",job)
        if not todo:return '没有待处理项目'
        if kind!='识别' and (not Path(cfg.get('root','')).is_absolute() or not Path(cfg['root']).is_dir()):
            raise ValueError('整理根目录不可用，请重新连接磁盘后继续')
        if kind=='识别':
            cfg['reuse']=True
            needs_model=self.rows("""select count(*) n from items i join photos p on p.id=i.pid
                left join edits e on e.pid=p.id where i.job=? and i.status='等待' and p.locked=0
                and coalesce(e.trash,0)=0 and p.state!='重复' and (? or coalesce(e.protected,0)=0)
                and (? or (p.descr='' and (p.tags='' or e.tag_override is not null) and p.model=''))""",
                job,bool(cfg.get('only')),bool(cfg.get('force')))[0]['n']
            if needs_model:
                progress('正在检查视觉模型…')
                vision.preflight(cfg)
            else:progress('复用已识别的描述和标签…')
        def one(item,prepare=False,result=None,error=None):
            i=item['pid']
            self.context.job=job
            try:
                if kind=='识别' and not self.rows("select 1 from items where job=? and pid=? and status='等待'",job,i):return
                r=self.photo(i)
                if (item['origin'] and item['origin']!=r['path']) or (item['hash'] and item['hash']!=r['h']):
                    raise ValueError('任务创建后文件位置或内容有变化，请重新选择照片')
                if self.rows("select 1 from items where pid=? and job>? and status='完成'",i,job):
                    self.sql("update items set status='跳过',error='已由更新的任务处理' where job=? and pid=?",job,i)
                    return
                if self.rows('select 1 from recycling where pid=?',i):
                    raise ValueError('回收操作中断，请先到记录中核对路径')
                if self.rows("select id from log where pid=? and status like '%核对%'",i):
                    raise ValueError('有未解决的移动记录，请先核对路径')
                if not (kind=='识别' and cfg.get('only')) and self.rows('select 1 from edits where pid=? and protected=1',i):
                    self.sql("update items set status='跳过',error='分类已锁定' where job=? and pid=?",job,i)
                    return
                if r['locked'] or r['state']=='重复' or self.rows('select pid from edits where pid=? and trash<>0',i):
                    reason='只读照片' if r['locked'] else '重复照片' if r['state']=='重复' else '已标记待删'
                    self.sql("update items set status='跳过',error=? where job=? and pid=?",reason,job,i)
                    return
                if kind=='识别':
                    from library import digest
                    p=Path(r['path'])
                    if p.is_symlink() or digest(p)!=r['h']:raise ValueError('原图已改变，请核对')
                    from catalog_details import identified,get
                    if not cfg.get('force') and identified(get(self,i)):
                        self.sql('update items set reused=1 where job=? and pid=?',job,i)
                    elif prepare:return str(p)
                    if error is not None:raise error
                    if ui is not None and not prepare and result is None:raise ValueError('模型未返回结果')
                    vision.recognize(self,i,cfg,result)
                elif kind=='复制':self.move(i,item['target'],cfg['root'],copy=True)
                else:self.move(i,item['target'],cfg['root'])
                self.complete_item({'batch':job,'pid':i})
            except (vision.Offline,InterruptedError):raise
            except Exception as e:
                with self.lock,self.db:
                    self.sql('begin')
                    changed=self.sql("""update items set status='失败',error=?
                        where job=? and pid=? and status='等待'""",str(e),job,i).rowcount
                    if changed and kind=='识别' and not cfg.get('only'):
                        self.sql("update photos set state='异常',note=? where id=? and state in ('未识别','异常')",str(e),i)
                raise
            finally:self.context.job=None
        if kind=='识别' and ui is not None:
            from recognition_queue import run
            cfg['workers']=ui.cfg.get('workers','自动')
            summary=run(todo,one,cfg,progress,ui,needs_model)
            return self.job_result(job)+' · '+summary
        msg=batch(todo,one,'仅识别' if cfg.get('only') else kind)
        if not isinstance(msg,str):return msg
        return self.job_result(job)+('  ·  '+cfg['_device'] if cfg.get('_device') else '')

    def rename_tree(self,old,new):
        from library import category
        new=category(new)
        names=self.cats()
        if old not in names or new==old or new.casefold().startswith(old.casefold()+'/'):
            raise ValueError('请选择不同的路径，不能移入自己的子分类')
        if self.pending_jobs():raise ValueError('请先继续或取消未完成任务')
        mapping={c:category(new+c[len(old):]) for c in names if c==old or c.startswith(old+'/')}
        with self.lock,self.db:
            self.sql('begin')
            for c in mapping:self.sql('delete from cats where name=?',c)
            for c in mapping.values():self.addcat(c)
            for table,field in [('photos','cat'),('photos','suggest'),('edits','album'),('log','before'),('log','after'),('move_prior','suggest')]:
                self.sql(f"""update {table} set {field}=? || substr({field},length(?)+1)
                    where {field}=? or substr({field},1,length(?)+1)=? || '/'""",new,old,old,old,old)
            for copy in self.rows("select op,previous from copies join log on log.id=copies.op where status='完成'"):
                state,suggestion=json.loads(copy['previous'])
                if suggestion in mapping:
                    self.sql('update copies set previous=? where op=?',json.dumps([state,mapping[suggestion]]),copy['op'])
        return mapping
