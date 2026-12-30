
"""Build a per-user Windows Installer package using Python 3.12 on Windows."""
import os, uuid, ctypes, tempfile
from pathlib import Path
import msilib as m
from msilib import schema, sequence

project=Path(__file__).resolve().parent
out=project/'dist'/'Shiguang-Studio-3.2.0.msi'
os.chdir(project/'dist'/'Studio320'/'Shiguang')
product='{19FF17D2-90F1-4DD9-913D-7477930401F8}'
db=m.init_database(str(out),schema,'Shiguang Studio',product,'3.2.0','Shiguang')
db.Close()
# The Python 3.12 msilib wrapper omits Database.Import. Set the string pool
# code page before inserting localized control captions.
api=ctypes.WinDLL('msi')
handle=ctypes.c_uint()
with tempfile.TemporaryDirectory() as td:
    Path(td,'codepage.idt').write_bytes(b'\r\n\r\n936\t_ForceCodepage\r\n')
    rc=api.MsiOpenDatabaseW(str(out),1,ctypes.byref(handle))
    if rc:raise OSError(rc,'MsiOpenDatabaseW')
    try:
        rc=api.MsiDatabaseImportW(handle,td,'codepage.idt') or api.MsiDatabaseCommit(handle)
        if rc:raise OSError(rc,'MSI codepage')
    finally:
        api.MsiCloseHandle(handle)
db=m.OpenDatabase(str(out),m.MSIDBOPEN_TRANSACT)
summary=db.GetSummaryInformation(2)
summary.SetProperty(m.PID_WORDCOUNT,10)
summary.Persist()
add=lambda table,*values:m.add_data(db,table,[values])
upgrade='{54E57AB3-EF58-4EEA-B2F2-E7A74E1C6788}'
add('Property','UpgradeCode',upgrade)
add('Property','SecureCustomProperties','APPDIR;OLDSTUDIO;NEWSTUDIO')
add('Upgrade',upgrade,'2.1.0','3.2.0',None,256,None,'OLDSTUDIO')
add('Upgrade',upgrade,'3.2.0',None,None,2,None,'NEWSTUDIO')
add('CustomAction','PreventDowngrade',19,None,'已安装更高版本的拾光。')
add('InstallExecuteSequence','PreventDowngrade','NEWSTUDIO AND NOT Installed',210)
add('Property','ARPNOMODIFY','1')
# Remove prior releases within the MSI rollback transaction before writing the new files.
m.add_data(db,'InstallExecuteSequence',[(a,c,1501 if a=='RemoveExistingProducts' else n)
                                      for a,c,n in sequence.InstallExecuteSequence])
m.add_data(db,'InstallUISequence',[r for r in sequence.InstallUISequence if r[-1]>0])
add('Property','DefaultUIFont','Body')
add('TextStyle','Body','Microsoft YaHei UI',9,None,0)
add('TextStyle','Heading','Microsoft YaHei UI',13,None,1)
add('InstallUISequence','ChooseFolder','NOT Installed AND UILevel = 5',1250)
add('CustomAction','SaveLocation',51,'ARPINSTALLLOCATION','[APPDIR]')
add('InstallExecuteSequence','SaveLocation','NOT Installed',1100)
dlg=m.Dialog(db,'ChooseFolder',50,50,402,302,3,'拾光  ·  Shiguang Studio 3.2.0','Path','Install','Cancel')
dlg.text('Header',16,10,370,23,3,r'{\Heading}选择安装位置')
dlg.text('Help',16,36,370,20,3,'在下方直接输入完整路径，或选择磁盘并双击文件夹。建议使用空的专用目录。')
dlg.control('Drive','DirectoryCombo',16,60,245,100,3|0x20000|0x40000,'APPDIR',None,'Up',None)
dlg.pushbutton('Up',267,59,54,20,3,'上一级','New').event('DirectoryListUp','0')
dlg.pushbutton('New',325,59,61,20,3,'新建目录','Folders').event('DirectoryListNew','0')
dlg.control('Folders','DirectoryList',16,83,370,99,3,'APPDIR',None,'Path',None)
dlg.text('Dest',16,187,350,12,3,'程序将安装到此目录')
dlg.control('Path','PathEdit',16,201,370,19,3,'APPDIR',None,'Install',None)
dlg.text('Notice',16,227,370,27,3,'仅为当前用户安装。若已安装 MSI 2.1 至 3.1，将替换旧程序。照片库、设置和模型保持原位。')
dlg.line('Line',0,259,402,1)
install=dlg.pushbutton('Install',244,269,69,22,3,'安装','Cancel')
install.event('SetTargetPath','APPDIR','1',1)
install.event('EndDialog','Return','1',2)
dlg.pushbutton('Cancel',317,269,69,22,3,'取消','Drive').event('EndDialog','Exit')
add('Directory','TARGETDIR',None,'SourceDir')
add('Directory','LocalAppDataFolder','TARGETDIR','.')
add('Directory','ProgramMenuFolder','TARGETDIR','.')
add('Directory','APPS','LocalAppDataFolder','Programs')
add('Directory','APPDIR','APPS','SHIGUANG|Shiguang Studio')
add('Feature','Studio',None,'Shiguang Studio',None,1,1,'APPDIR',0)
dirs={Path('.'):'APPDIR'}
cab=m.CAB('studio.cab')
for i,p in enumerate(sorted(Path('.').rglob('*'))):
    parent=dirs[p.parent]
    if p.is_dir():
        dirs[p]='D'+str(i)
        add('Directory',dirs[p],parent,f'D{i}|{p.name}')
        continue
    if p.suffix.lower() in {'.db','.jpg','.png','.gguf'}:raise ValueError(p)
    f='F'+str(i)
    c='C'+str(i)
    guid='{'+str(uuid.uuid5(uuid.UUID(product.strip('{}')),p.as_posix())).upper()+'}'
    add('Component',c,guid,parent,256,None,f)
    add('FeatureComponents','Studio',c)
    n,_=cab.append(str(p),p.name,f)
    add('File',f,c,f'{f}.BIN|{p.name}',p.stat().st_size,None,None,512,n)
    if p==Path('Shiguang.exe'):
        add('Shortcut','StudioLink','ProgramMenuFolder','SHIGUANG|Shiguang Studio',c,
            '[#'+f+']',None,'Shiguang Studio',None,None,None,1,'APPDIR')
# FCI uses narrow temporary paths. Keep its work directory relative.
previous={k:os.environ.get(k) for k in ('TMP','TEMP')}
try:
    os.environ.update(TMP='.',TEMP='.')
    m.FCICreate('studio.cab',cab.files)
finally:
    for k,v in previous.items():
        if v is not None:os.environ[k]=v
        else:os.environ.pop(k,None)
add('Media',1,cab.index,None,'#studio.cab',None,None)
m.add_stream(db,'studio.cab','studio.cab')
db.Commit()
del db
Path('studio.cab').unlink()
print(out,out.stat().st_size,cab.index)

