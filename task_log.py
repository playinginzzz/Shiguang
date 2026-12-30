"""Stored job summaries and safe retries. The UI never replays finished operations."""
import json
from pathlib import Path


class TaskLog:
    def init_task_log(self):
        fields={row['name'] for row in self.rows('pragma table_info(items)')}
        for column,kind in [('origin','text'),('hash','text'),('reused','integer default 0')]:
            if column not in fields:self.sql(f'alter table items add column {column} {kind}')
        self.sql('create index if not exists item_pid on items(pid,job)')
        self.sql('create table if not exists job_errors(job integer primary key,message text)')

    def job_summary(self,job=None,limit=100):
        # Keep unfinished jobs visible even if many new batches have been created.
        where="j.id=?" if job is not None else """(j.id in (select id from jobs order by id desc limit ?)
            or j.id in (select job from items where status in ('等待','待核对')))"""
        rows=self.rows(f"""select j.id,j.kind,j.settings,j.stamp,count(*) total,
            sum(t.status='等待') waiting,sum(t.status='失败') failed,
            sum(t.status='待核对') conflict,sum(t.status='完成') completed,
            sum(t.status='取消') cancelled,sum(t.status='跳过') skipped,
            sum(t.status='完成' and t.reused=1) reused,
            sum(t.status='完成' and p.state in ('待确认','新分类')
                and p.suggest<>'' and coalesce(e.trash,0)=0 and coalesce(e.protected,0)=0 and p.locked=0
                and (owner.job is null or owner.job=j.id)) pending,
            coalesce(err.message,'') error,
            (select count(*) from log where batch=j.id and status='完成') undoable
            from jobs j join items t on t.job=j.id join photos p on p.id=t.pid
            left join edits e on e.pid=p.id left join job_errors err on err.job=j.id
            left join proposals owner on owner.pid=p.id
            where {where} group by j.id order by j.id desc""",job if job is not None else limit)
        for r in rows:
            cfg=json.loads(r.pop('settings'))
            r['name']=('仅识别' if cfg.get('only') else '智能整理') if r['kind']=='识别' else r['kind']+'归档'
            r['detail']=(cfg.get('model') if cfg.get('engine')=='Ollama' else Path(cfg.get('gguf','')).name) if r['kind']=='识别' else cfg.get('root','')
            r['done']=r['total']-r['waiting']
            if r['kind']!='识别' or cfg.get('only'):r['pending']=0
        return rows

    def job_details(self,job,status='',offset=0,limit=100):
        extra=' and t.status=?' if status else ''
        args=(job,status) if status else (job,)
        return self.rows(f"""select t.pid,t.status,t.error,t.reused,t.target,p.path,p.suggest,p.state,t.origin,
                   l.src original,l.dst destination,l.status operation
                   from items t join photos p on p.id=t.pid
                   left join log l on l.id=(select max(id) from log where batch=t.job and pid=t.pid and reverses is null)
                   where t.job=? {extra}
                   order by case t.status when '待核对' then 0 when '失败' then 1 when '等待' then 2
                       when '跳过' then 3 else 4 end,t.rowid limit ? offset ?""",*args,limit,offset)

    def retry_failures(self,job):
        """Requeue only failed records; never re-open a newer decision or completed step."""
        with self.lock,self.db:
            self.sql('begin')
            if self.rows("select 1 from items where job=? and status='等待'",job):
                raise ValueError('请先继续或取消未完成的部分')
            eligible=self.sql("""update items set status='等待',error='',reused=0
                where job=? and status='失败'
                and not exists (select 1 from items newer where newer.pid=items.pid and newer.job>items.job
                                and newer.status in ('等待','完成','待核对'))
                and not exists (select 1 from log l where l.pid=items.pid and
                                (l.status like '%核对%' or l.status in ('复制中','执行中')))
                and not exists (select 1 from recycling r where r.pid=items.pid)
                and not exists (select 1 from edits e where e.pid=items.pid and e.trash<>0)""",job).rowcount
            if not eligible:
                raise ValueError('没有可重试的失败项。请检查后续任务、待删状态和整理记录。')
            return eligible

    def job_result(self,job):
        r=self.job_summary(job)[0]
        verb='完成' if r['kind']=='识别' else '已'+r['kind']
        sections=[f"{r['name']}  处理 {r['done']}/{r['total']}",f"{verb} {r['completed']}"]
        for key,title in [('reused','复用'),('pending','待确认'),('skipped','跳过'),('failed','失败'),
                          ('conflict','待核对'),('waiting','待继续'),('cancelled','已取消')]:
            if r[key]:sections.append(f"{title} {r[key]}")
        if r['skipped'] and r['kind']!='识别':sections.append('跳过项保留原图，详见任务中心')
        return '  ·  '.join(sections)
