"""Package a clean portable copy. No user settings or model weights."""
import hashlib, json, os, subprocess, tempfile
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

src=Path('dist/Studio320/Shiguang')
package=Path('dist/Shiguang-Portable-3.2.0-x64.zip')
with ZipFile(package,'w',ZIP_DEFLATED,compresslevel=6) as z:
    for p in sorted(src.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(src)
        if rel.parts[0] not in ('Shiguang.exe','licenses','_internal'):raise ValueError(rel)
        if p.suffix.lower() in ('.db','.sqlite','.log','.gguf','.jpg','.png','.key','.pfx') or p.name=='preferences.json':raise ValueError(rel)
        z.write(p,'Shiguang/'+rel.as_posix())
    z.writestr('Shiguang/portable.flag','3.2\n')
    z.writestr('Shiguang/使用说明.txt','完整解压到可写目录，打开 Shiguang.exe。保留 portable.flag 与 userdata。升级先退出，备份并迁移 userdata。照片与模型是外部引用，移动后可能需要重新指定路径。智能整理会移动原图。仅识别只生成描述与标签。')
package.with_suffix('.zip.sha256').write_text(hashlib.sha256(package.read_bytes()).hexdigest()+'\n')
with tempfile.TemporaryDirectory(dir='build') as tmp:
    with ZipFile(package) as z:z.extractall(tmp)
    base=Path(tmp)/'Shiguang'
    prefs=base/'userdata/Shiguang/Library/preferences.json'
    for n in range(2):
        env=dict(os.environ,QT_QPA_PLATFORM='offscreen',APPDATA=tmp,LOCALAPPDATA=tmp)
        subprocess.run([str(base/'Shiguang.exe'),'--portable-test'],env=env,timeout=40,check=True)
        assert prefs.is_file() and prefs.with_name('library.db').is_file()
        assert not (Path(tmp)/'Shiguang/Library').exists()
        cfg=json.loads(prefs.read_text('utf8'))
        if n:assert cfg['model']=='portable-check'
        else:
            cfg['model']='portable-check'
            prefs.write_text(json.dumps(cfg),'utf8')
            target=base.with_name('拾光 测试')
            base.rename(target)
            base=target
            prefs=base/'userdata/Shiguang/Library/preferences.json'
print('Portable moved and reopened with preferences intact',package.stat().st_size)
