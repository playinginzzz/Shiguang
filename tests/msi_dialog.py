
"""Test UI actions only. Never call ExecuteAction or register a product."""
import ctypes as c
from ctypes import wintypes as w
import os, threading, time, tempfile, msilib
from pathlib import Path
msi=c.WinDLL("msi")
ui=c.WinDLL("user32")
file=Path(__file__).resolve().parents[1]/'dist'/'Shiguang-Studio-3.2.0.msi'
db=msilib.OpenDatabase(str(file),0)
view=db.OpenView("SELECT * FROM `Control`")
view.Execute(None)
assert any(r.GetString(10)=='安装' for r in iter(view.Fetch,None))
view.Close()
db.Close()
enum=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
def widgets(parent=None):
    out=[]
    def visit(hwnd,_):
        pid=w.DWORD()
        ui.GetWindowThreadProcessId(hwnd,c.byref(pid))
        if pid.value==os.getpid():
            text=c.create_unicode_buffer(512)
            name=c.create_unicode_buffer(96)
            ui.GetClassNameW(hwnd,name,96)
            ui.GetWindowTextW(hwnd,text,512)
            out.append((hwnd,name.value,text.value))
        return True
    if parent:ui.EnumChildWindows(parent,enum(visit),0)
    else:ui.EnumWindows(enum(visit),0)
    return out

def check(rc):
    if rc:raise RuntimeError(rc)

def run(path,cancel):
    package=w.UINT()
    check(msi.MsiOpenPackageExW(str(file),1,c.byref(package)))
    check(msi.MsiDoActionW(package,'FindRelatedProducts'))
    old=c.create_unicode_buffer(512)
    size=w.DWORD(512)
    check(msi.MsiGetPropertyW(package,'OLDSTUDIO',old,c.byref(size)))
    print('Detected upgrade:',old.value,flush=True)
    for step in ['CostInitialize','FileCost','CostFinalize']:
        check(msi.MsiDoActionW(package,step))
    def interact():
        for _ in range(100):
            dialog=next((hwnd for hwnd,_,t in widgets() if 'Shiguang Studio 3.2.0' in t),None)
            if dialog:break
            time.sleep(.04)
        if not dialog:raise RuntimeError('No directory dialog')
        time.sleep(.25)
        items=widgets(dialog)
        print('controls:',[n for _,n,_ in items],flush=True)
        buttons={t:h for h,n,t in items if n.lower()=='button'}
        if not cancel:
            edit=next(h for h,n,t in items if 'edit' in n.lower() and ':\\' in t)
            ui.SetWindowTextW(edit,str(path))
            ui.PostMessageW(dialog,0x28,buttons['安装'],1)
            time.sleep(.1)
        ui.PostMessageW(buttons['取消' if cancel else '安装'],0xF5,0,0)
    thread=threading.Thread(target=interact,daemon=True)
    thread.start()
    try:
        rc=msi.MsiDoActionW(package,'ChooseFolder')
        print("result",rc,flush=True)
        if cancel:
            assert rc==1602
        else:
            check(rc)
            result=c.create_unicode_buffer(512)
            length=w.DWORD(512)
            check(msi.MsiGetTargetPathW(package,'APPDIR',result,c.byref(length)))
            print(result.value)
            assert Path(result.value)==path
    finally:
        msi.MsiCloseHandle(package)

msi.MsiSetInternalUI(5,None)
with tempfile.TemporaryDirectory() as temp:
    target=Path(temp)/'自定义 Studio Folder'
    run(target,False)
    run(target,True)
    assert not (target/'Shiguang.exe').exists()





