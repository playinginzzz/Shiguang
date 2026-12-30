"""Only local inference runs in parallel. The queue owner commits each result."""
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
import batch_capacity as capacity
import vision

def memory_error(exc):
    return isinstance(exc,MemoryError) or any(s in str(exc).lower() for s in
        ('out of memory','oom','allocate','requires more','显存不足','内存不足','cuda error'))

def run(todo,one,cfg,progress,ui,fresh):
    cancel=ui.cancel
    paused=ui.paused
    def checkpoint():
        while paused.is_set() and not cancel.wait(.15):pass
        if cancel.is_set():raise InterruptedError('已停止，未完成项可继续')
    def notify(msg):
        ui.currentStep=msg
        progress(msg)
    model_cfg=dict(cfg,_cancel=cancel)
    width=1
    warm_limit=0
    manual=str(cfg.get('workers','自动'))
    try:
        if fresh>=2 and manual in ('2','3','4'):
            r=capacity.resources(cfg['model'])
            if not r['active']:warm_limit=int(manual)
            else:width=min(int(manual),capacity.capacity(r))
        elif fresh>=32 and manual!='1':
            width=capacity.calibrate(model_cfg,notify,checkpoint)
        checkpoint()
    except InterruptedError:
        if cancel.is_set():return '已停止'
        raise
    queue=deque(todo)
    flying={}
    first_error=None
    failed=done=inferred=0
    start=last_check=time.monotonic()
    last_update=0
    last_refresh=start
    def status(force=False):
        nonlocal last_update,last_refresh
        now=time.monotonic()
        if not force and now-last_update<.2:return
        last_update=now
        ui.advanced.emit(done,len(todo))
        rate=inferred/max(.001,now-start)
        waiting=len(todo)-done
        msg=f'识别 {done}/{len(todo)} · '+('串行' if width==1 else f'请求上限 {width}')+f' · 待处理 {waiting} · 失败 {failed}'
        if inferred:
            from task_center import duration
            msg+=f' · {rate*60:.1f} 张/分'
            if waiting:msg+=' · 预计 '+duration(waiting*max(.001,now-start)/done)
        elif not fresh:msg='复用与核对 '+str(done)+'/'+str(len(todo))+f' · 待处理 {waiting} · 失败 {failed}'
        notify(msg)
        if now-last_refresh>2:
            ui.changed.emit()
            last_refresh=now
    def finish(item,result=None,error=None):
        nonlocal failed,done,inferred,width
        try:
            one(item,result=result,error=error)
            inferred+=1
        except (vision.Offline,InterruptedError):raise
        except Exception:
            failed+=1
            width=1
        done+=1
    status(True)
    with ThreadPoolExecutor(max_workers=warm_limit or width,thread_name_prefix='local-vision') as pool:
        while queue or flying:
            if not flying:
                if first_error:raise first_error
                if cancel.is_set():break
                if paused.is_set():
                    before=time.monotonic()
                    while paused.is_set() and not cancel.wait(.15):pass
                    start+=time.monotonic()-before
                    continue
            if warm_limit and inferred and not failed and queue and not cancel.is_set():
                r=capacity.resources(cfg['model'])
                width=min(warm_limit,capacity.capacity(dict(r,load=0)))
                warm_limit=0
                status(True)
            if width>1 and time.monotonic()-last_check>30:
                last_check=time.monotonic()
                r=capacity.resources(cfg['model'])
                # A busy GPU during our own batch is expected. Check memory and other models.
                width=min(width,capacity.capacity(dict(r,load=0)))
            while queue and len(flying)<width and not (paused.is_set() or cancel.is_set() or first_error):
                item=queue.popleft()
                try:path=one(item,prepare=True)
                except (vision.Offline,InterruptedError):raise
                except Exception:
                    failed+=1
                    path=None
                if path is None:
                    done+=1
                    status()
                    continue
                future=pool.submit(vision.infer,model_cfg,vision.VISION_PROMPT,path)
                flying[future]=(item,width)
            if not flying:continue
            ready,_=wait(flying,return_when=FIRST_COMPLETED)
            for future in ready:
                item,submitted=flying.pop(future)
                try:answer=future.result()
                except (vision.Offline,InterruptedError) as exc:
                    if not cancel.is_set():first_error=exc
                except Exception as exc:
                    width=1
                    if memory_error(exc):
                        if submitted>1:queue.appendleft(item)
                        else:first_error=vision.Offline('内存不足，任务已保留。请释放资源后继续。')
                    else:finish(item,error=exc)
                else:finish(item,result=answer)
                status()
    status(True)
    if not inferred:return '未产生新识别结果'
    return ('串行' if width==1 else f'请求上限 {width}')+f' · {60*inferred/max(.001,time.monotonic()-start):.1f} 张/分'
