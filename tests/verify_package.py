"""Extract MSI cabinet, verify metadata, paths and bytes without product registration."""
from pathlib import Path
import msilib,ctypes as c,hashlib,tempfile,subprocess,os
root=Path(__file__).resolve().parents[1]
package=root/'dist'/'Shiguang-Studio-3.2.0.msi'
src=root/'dist'/'Studio320'/'Shiguang'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(package)==Path(str(package)+'.sha256').read_text().strip().lower()
db=msilib.OpenDatabase(str(package),0)
def rows(table,*cols):
    view=db.OpenView('SELECT '+','.join('`'+x+'`' for x in cols)+' FROM `'+table+'`')
    view.Execute(None)
    result=[tuple(r.GetString(i+1) for i in range(len(cols))) for r in iter(view.Fetch,None)]
    view.Close()
    return result
props=dict(rows('Property','Property','Value'))
assert props['ProductVersion']=='3.2.0'
assert (props['UpgradeCode'],'2.1.0','3.2.0','OLDSTUDIO') in rows('Upgrade','UpgradeCode','VersionMin','VersionMax','ActionProperty')
seq=dict(rows('InstallExecuteSequence','Action','Sequence'))
assert int(seq['FindRelatedProducts'])<int(seq['InstallInitialize'])<int(seq['RemoveExistingProducts'])<int(seq['InstallFiles'])
dirs={k:(p,n.split('|')[-1]) for k,p,n in rows('Directory','Directory','Directory_Parent','DefaultDir')}
components=dict(rows('Component','Component','Directory_'))
files=rows('File','File','Component_','FileName')
db.Close()
api=c.WinDLL('msi')
def check(rc):
    if rc:raise OSError(rc)
def extract(cab):
    handle,view,record=c.c_uint(),c.c_uint(),c.c_uint()
    try:
        check(api.MsiOpenDatabaseW(str(package),0,c.byref(handle)))
        check(api.MsiDatabaseOpenViewW(handle,"SELECT `Data` FROM `_Streams` WHERE `Name`='studio.cab'",c.byref(view)))
        check(api.MsiViewExecute(view,0))
        check(api.MsiViewFetch(view,c.byref(record)))
        buf=c.create_string_buffer(1024*1024)
        with cab.open('wb') as f:
            while True:
                size=c.c_uint(len(buf))
                check(api.MsiRecordReadStream(record,1,buf,c.byref(size)))
                if not size.value:break
                f.write(buf.raw[:size.value])
    finally:
        for h in (record,view,handle):api.MsiCloseHandle(h)
with tempfile.TemporaryDirectory(dir=root/'build') as temp:
    base=Path(temp)
    dest=base/'拾光 安装测试'
    cab=base/'studio.cab'
    extract(cab)
    subprocess.run(['expand.exe',str(cab),'-F:*',str(base)],stdout=subprocess.DEVNULL,check=True)
    for key,comp,name in files:
        path=Path(name.split('|')[-1])
        d=components[comp]
        while d!='APPDIR':
            d,part=dirs[d]
            path=Path(part)/path
        assert (dest/path).resolve().is_relative_to(dest)
        assert sha(src/path)==sha(base/key),path
        (dest/path).parent.mkdir(exist_ok=True,parents=True)
        (base/key).rename(dest/path)
    assert len(files)==sum(p.is_file() for p in src.rglob('*'))
    subprocess.run([str(dest/'Shiguang.exe'),'--self-test'],env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),check=True,timeout=40)
    print('Verified MSI upgrade rules, files and extracted startup:',len(files))



