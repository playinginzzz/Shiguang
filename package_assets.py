"""Build application assets and collect notices for the bundled libraries."""
from pathlib import Path
import os,shutil,sys
from importlib.metadata import distribution

def icon():
    os.environ['QT_QPA_PLATFORM']='offscreen'
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage,QPainter,QColor
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtCore import QRectF, Qt
    from controls import PATHS
    from PIL import Image
    app=QApplication([])
    img=QImage(256,256,QImage.Format_RGBA8888)
    img.fill(Qt.transparent)
    p=QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor('#7866e9'))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(5,5,246,246,60,60)
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS["mark"]}" fill="none" stroke="#fff6ea" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    QSvgRenderer(svg.encode()).render(p,QRectF(23,23,210,210))
    p.end()
    Image.frombytes('RGBA',(256,256),bytes(img.bits())).save('build/Shiguang.ico')

def runtime(dest):
    shutil.copyfile('桌面版.md',dest/'使用说明.txt')
    shutil.copytree('licenses',dest/'licenses',dirs_exist_ok=True,ignore=shutil.ignore_patterns('LICENSE-llama.cpp'))
    for pkg in ['PySide6-Essentials','shiboken6','pillow','pyinstaller','numpy']:
        dist=distribution(pkg)
        for f in dist.files:
            if '.dist-info/licenses/' in str(f):
                folder=dest/'licenses'/pkg
                folder.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(dist.locate_file(f),folder/f.name)
    shutil.copyfile(Path(sys.base_prefix)/'LICENSE.txt',dest/'licenses'/'Python.txt')

if __name__=='__main__':
    if len(sys.argv)==1:icon()
    else:runtime(Path(sys.argv[1]))
