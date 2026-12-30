"""Verified copies and explicit system recycle-bin operations."""
import os,shutil,tempfile,json
from pathlib import Path

def checked(path,h):
    from library import digest
    if path.is_symlink() or not path.is_file() or path.resolve()!=path or digest(path)!=h:
        raise ValueError('文件已变动或失联，未操作：'+str(path))

def recycle(path,h):
    """IFileOperation with FOFX_RECYCLEONDELETE. Never retry using permanent deletion."""
    import ctypes as c
    import uuid
    checked(path,h)
    if os.name!='nt' or c.windll.kernel32.GetDriveTypeW(str(path.anchor))!=3:
        raise OSError('仅支持 Windows 本地固定磁盘的回收站')
    def guid(value):return c.create_string_buffer(uuid.UUID(value).bytes_le)
    def verify(hr):
        if hr<0:raise OSError(f'系统回收站不可用 (0x{hr & 0xffffffff:08X})')
    ptr=c.c_void_p
    def method(obj,slot,*types):
        table=c.cast(obj,c.POINTER(c.POINTER(ptr))).contents
        return c.WINFUNCTYPE(c.c_long,ptr,*types)(table[slot])
    ole=c.windll.ole32
    shell=c.windll.shell32
    op,item=ptr(),ptr()
    verify(ole.CoInitializeEx(None,2))
    try:
        verify(ole.CoCreateInstance(guid('3ad05575-8857-4850-9277-11b85bdb8e09'),None,1,
                                    guid('947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8'),c.byref(op)))
        verify(shell.SHCreateItemFromParsingName(str(path),None,
                        guid('43826d1e-e718-42ee-bc55-a1e261c37bfe'),c.byref(item)))
        # SetOperationFlags, DeleteItem, PerformOperations, GetAnyOperationsAborted
        verify(method(op,5,c.c_uint)(op,0x80000|0x100000|0x400|0x4|0x40))
        verify(method(op,18,ptr,ptr)(op,item,None))
        verify(method(op,21)(op))
        aborted=c.c_int()
        verify(method(op,22,ptr)(op,c.byref(aborted)))
        if aborted.value or path.exists():raise OSError('系统未完成回收操作')
    finally:
        for obj in (item,op):
            if obj:method(obj,2)(obj)
        ole.CoUninitialize()

def recycle_original(lib,pid):
    r=lib.photo(pid)
    if r['locked'] or lib.rows("""select pid from items where pid=? and status in ('等待','待核对')""",pid):
        raise ValueError('只读照片或任务中的照片不可删除')
    if lib.rows("select id from log where pid=? and (status='执行中' or status like '%核对%')",pid):
        raise ValueError('请先核对整理记录')
    recorded_recycle(lib,pid,None,Path(r['path']),r['h'])

def recorded_recycle(lib,pid,op,path,h):
    """Write intent first, then reconcile only the index. Never replay a deletion."""
    checked(path,h)
    lib.sql('insert into recycling(pid,op,path,h) values(?,?,?,?)',pid,op,str(path),h)
    try:
        recycle(path,h)
    except Exception:
        if path.exists():
            lib.sql('delete from recycling where pid=?',pid)
        raise
    finish_recycling(lib,pid,op)

def finish_recycling(lib,pid,op):
    with lib.lock,lib.db:
        lib.sql('begin')
        if op is None:
            lib.sql("insert into edits(pid,trash) values(?,2) on conflict(pid) do update set trash=2",pid)
            lib.sync_duplicates([pid])
        else:
            action=lib.rows('select l.before,l.after,c.previous from log l join copies c on c.op=l.id where l.id=? and pid=?',op,pid)[0]
            state,suggest=json.loads(action['previous'])
            lib.sql("""update photos set cat=?,state=case when state='已复制' then ? else state end,
                       suggest=case when state='已复制' then ? else suggest end where id=? and cat=?""",
                    action['before'],state,suggest,pid,action['after'])
            lib.sql("update log set status='已撤销' where id=?",op)
        lib.sql('delete from recycling where pid=?',pid)

def reconcile_recycling(lib):
    count=0
    for r in lib.rows('select * from recycling'):
        path=Path(r['path'])
        try:
            if not path.parent.is_dir() or path.resolve()!=path:continue
            try:path.stat()
            except FileNotFoundError:
                finish_recycling(lib,r['pid'],r['op'])
            else:
                checked(path,r['h'])
                lib.sql('delete from recycling where pid=?',r['pid'])
            count+=1
        except (OSError,ValueError):continue
    return count

def export_photo(row,folder):
    src=Path(row['path'])
    checked(src,row['h'])
    dst=folder/src.name
    if dst.exists() or dst.is_symlink():raise FileExistsError('目标已存在，未覆盖')
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage=Path(temp)/'photo.partial'
        shutil.copy2(src,stage)
        checked(stage,row['h'])
        if os.name=='nt':stage.rename(dst)
        else:os.link(stage,dst)

def identity(p):
    st=p.stat()
    return str((st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns))

def copy_photo(lib,r,dst,category):
    src=Path(r['path'])
    checked(src,r['h'])
    if dst.exists() or dst.is_symlink() or lib.rows('select id from photos where path=?',str(dst)):
        raise ValueError('目标已存在或已登记，未覆盖')
    batch=getattr(lib.context,'job',None)
    with tempfile.TemporaryDirectory(dir=dst.parent) as td:
        tmp=Path(td)/'photo.partial'
        shutil.copy2(src,tmp)
        checked(tmp,r['h'])
        checked(src,r['h'])
        # Keep a journal before publishing the file. Never replace an existing destination.
        op=lib.sql("""insert into log(pid,src,dst,h,before,after,status,batch)
            values(?,?,?,?,?,?,'复制中',?)""",r['id'],str(src),str(dst),r['h'],r['cat'],category,batch).lastrowid
        try:
            if os.name=='nt':tmp.rename(dst)
            else:os.link(tmp,dst)
        except OSError:
            lib.sql("update log set status='未复制' where id=?",op)
            raise
        checked(dst,r['h'])
        with lib.lock,lib.db:
            lib.sql('begin')
            lib.sql("insert into copies values(?,?,?)",op,identity(dst),json.dumps([r['state'],r['suggest']]))
            lib.sql("update photos set cat=?,state='已复制',suggest='' where id=?",category,r['id'])
            lib.sql("update log set status='完成' where id=?",op)
            lib.complete_item(dict(batch=batch,pid=r['id']))

def undo_copy(lib,op,r,copy):
    src,dst=Path(op['src']),Path(op['dst'])
    if r['path']!=str(src) or r['h']!=op['h'] or op['status']!='完成':
        raise ValueError('原图路径或操作状态已变化')
    if lib.rows("select id from log where pid=? and id>? and status='完成'",r['id'],op['id']):
        raise ValueError('请先撤销该照片较新的整理记录')
    if lib.rows('select id from photos where path=?',str(dst)) or identity(dst)!=copy['identity']:
        raise ValueError('副本已导入图库或已改变，未操作')
    checked(src,r['h'])
    recorded_recycle(lib,r['id'],op['id'],dst,op['h'])
