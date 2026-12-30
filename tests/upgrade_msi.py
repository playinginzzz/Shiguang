"""Install two uniquely identified test copies in a disposable per-user directory."""
import ctypes,msilib,os,subprocess,shutil,uuid,time,sys,hashlib,json
from pathlib import Path

root=Path(__file__).resolve().parents[1]
def guid():return '{'+str(uuid.uuid4()).upper()+'}'
def clone(folder,version,upgrade,product):
    target=folder/('isolated-'+version+'.msi')
    shutil.copyfile(root/'dist'/('Shiguang-Studio-'+version+'.msi'),target)
    for retry in range(12):
        try:
            db=msilib.OpenDatabase(str(target),msilib.MSIDBOPEN_TRANSACT)
            break
        except msilib.MSIError:
            if retry==11:
                handle=ctypes.c_uint()
                rc=ctypes.windll.msi.MsiOpenDatabaseW(str(target),1,ctypes.byref(handle))
                if not rc:ctypes.windll.msi.MsiCloseHandle(handle)
                raise RuntimeError((rc,target,target.stat().st_size))
            time.sleep(.5)
    def sql(q):
        view=db.OpenView(q)
        view.Execute(None)
        rows=[r.GetString(1) for r in iter(view.Fetch,None)] if q.startswith('SELECT') else []
        view.Close()
        return rows
    for k,v in [('ProductName','Shiguang Isolated Test'),('ProductCode',product),('UpgradeCode',upgrade)]:
        sql(f"UPDATE `Property` SET `Value`='{v}' WHERE `Property`='{k}'")
    sql('DELETE FROM `Shortcut`')
    view=db.OpenView("SELECT * FROM `Upgrade`")
    view.Execute(None)
    rules=[(upgrade,r.GetString(2) or None,r.GetString(3) or None,r.GetString(4) or None,
            r.GetInteger(5),r.GetString(6) or None,r.GetString(7)) for r in iter(view.Fetch,None)]
    view.Close()
    sql('DELETE FROM `Upgrade`')
    msilib.add_data(db,'Upgrade',rules)
    for key in sql('SELECT `Component` FROM `Component`'):
        sql(f"UPDATE `Component` SET `ComponentId`='{guid()}' WHERE `Component`='{key}'")
    si=db.GetSummaryInformation(1)
    si.SetProperty(msilib.PID_REVNUMBER,guid())
    si.Persist()
    del si
    db.Commit()
    assert sql('SELECT `UpgradeCode` FROM `Upgrade`')==[upgrade]*(2 if version=='3.2.0' else 1)
    assert sql("SELECT `Value` FROM `Property` WHERE `Property`='ProductCode'")==[product]
    db.Close()
    return target

def prepare():
    upgrade,old,new=guid(),guid(),guid()
    folder=root/'build'/('upgrade-test-'+uuid.uuid4().hex)
    folder.mkdir()
    packages=[clone(folder,'2.3.0',upgrade,old),clone(folder,'3.2.0',upgrade,new)]
    data=[upgrade,old,new]+[hashlib.sha256(p.read_bytes()).hexdigest() for p in packages]
    print(folder.name,hashlib.sha256(json.dumps(data).encode()).hexdigest())
    (folder/'check.json').write_text(json.dumps(data))

def test(name,checksum):
    def installed(code):return ctypes.windll.msi.MsiQueryProductStateW(code)==5
    folder=(root/'build'/name).resolve()
    if folder.parent!=(root/'build').resolve() or not folder.name.startswith('upgrade-test-'):raise ValueError(name)
    meta=(folder/'check.json').read_bytes()
    assert hashlib.sha256(meta).hexdigest()==checksum
    upgrade,old,new,*hashes=json.loads(meta)
    packages=[folder/('isolated-'+v+'.msi') for v in ['2.3.0','3.2.0']]
    assert all(hashlib.sha256(p.read_bytes()).hexdigest()==h for p,h in zip(packages,hashes,strict=True))
    assert not installed(old) and not installed(new)
    dest=folder/'自定义 测试路径'
    if not dest.exists():
        def run(mode,item,log):
            args=['msiexec.exe',mode,str(item),'/qn','/norestart','/L*v',str(root/'build'/log)]
            cmd=subprocess.list2cmdline(args)
            if mode=='/i':cmd+=f' APPDIR="{dest}"'
            subprocess.run(cmd,check=True,timeout=180)
        try:
            for idx,package in enumerate(packages):
                run('/i',package,f'upgrade-{idx}.log')
                assert installed([old,new][idx])
                assert not installed([new,old][idx])
                exe=dest/'Shiguang.exe'
                assert exe.is_file()
                subprocess.run([str(exe),'--self-test'],env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),check=True,timeout=45)
                print('Installed and self-tested',package.name,flush=True)
        finally:
            for product in [new,old]:
                if installed(product):run('/x',product,'upgrade-uninstall.log')
        assert not installed(old) and not installed(new) and not (dest/'Shiguang.exe').exists()
        print('Isolated upgrade and uninstall passed')
        (folder/'check.json').unlink()
        for pkg in packages:pkg.unlink()
        if not list(folder.iterdir()):folder.rmdir()

if __name__=='__main__':
    if len(sys.argv)==1:prepare()
    else:test(*sys.argv[1:])



