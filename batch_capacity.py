"""Conservative local Ollama calibration; never change the running server."""
import ctypes,os,subprocess,tempfile,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image,ImageDraw
import vision

def resources(model):
    cpu=os.cpu_count() or 1
    ram=free=total=load=0
    if os.name=='nt':
        status=(ctypes.c_ulonglong*8)()
        status[0]=ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            ram=status[2]//1048576
    try:
        exe=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32/nvidia-smi.exe'
        if not exe.is_file():raise OSError()
        text=subprocess.check_output([str(exe),'--query-gpu=memory.total,memory.free,utilization.gpu',
            '--format=csv,noheader,nounits'],timeout=4,creationflags=subprocess.CREATE_NO_WINDOW,text=True)
        total,free,load=map(int,text.strip().split(','))
    except (OSError,ValueError,subprocess.SubprocessError):pass
    active=resident=0
    try:
        active_models=vision.request('ps',timeout=3)['models']
        active=len(active_models)
        for m in active_models:
            if m.get('name') in (model,model+':latest') and m.get('size_vram',0)>=m.get('size',1)*.95:
                resident=m['size_vram']//1048576
    except (OSError,ValueError,KeyError,TypeError):pass
    return dict(cpu=cpu,ram=ram,total=total,free=free,load=load,active=active,resident=resident)

def capacity(r):
    if r['active']!=1 or not r['resident'] or r['load']>=95:return 1
    margin=max(768,r['resident']//6)
    return max(1,min(4,r['cpu']//3,(r['ram']-2048)//1024,
                     1+(r['free']-1024)//margin))

def select_width(cfg,progress,checkpoint,measure):
    best=1
    baseline=None
    for n in range(1,5):
        checkpoint()
        if n>1:
            r=resources(cfg['model'])
            if r['load']>=95:
                time.sleep(1.2)
                checkpoint()
                r=resources(cfg['model'])
            progress(f"GPU 空闲 {r['free']} MiB · 内存可用 {r['ram']} MiB · 当前 {best} 路")
            if n>capacity(r):break
        progress(f'使用合成图评估 {n} 路吞吐…')
        try:
            runs=[measure(n) for _ in range(2)]
        except InterruptedError:raise
        except Exception as exc:
            progress('探测未完成，回退串行 · '+str(exc))
            return 1
        speed=2*60*n/sum(runs)
        progress(f'{n} 路实测 {speed:.1f} 张/分')
        if baseline and (speed<baseline*1.12 or 60*n/max(runs)<baseline*1.03):break
        baseline,best=speed,n
    return best

def calibrate(cfg,progress,checkpoint):
    r=resources(cfg['model'])
    progress(f"CPU {r['cpu']} 线程 · 可用内存 {r['ram']} MiB · 显存余量 {r['free']} MiB")
    if (r['active'] and not r['resident']) or r['active']>1 or r['cpu']<6 or r['ram']<4096 or r['free']<1792 or r['load']>=95:
        return 1
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=4) as workers:
        serial=0
        seed=time.monotonic_ns()%101
        def run(path):
            data=vision.infer(cfg,vision.VISION_PROMPT,path)
            if not data.get('description') or not data.get('labels'):raise ValueError('合成图结果不完整')
        def measure(n):
            nonlocal serial
            checkpoint()
            paths=[]
            for i in range(n):
                serial+=1
                path=Path(tmp)/f'{serial}.png'
                im=Image.new('RGB',(256,192),'#ebecea')
                dx=(serial*7+seed)%13
                ImageDraw.Draw(im).ellipse((52+dx,26,192+dx,166),fill=(180+(serial+seed)%42,40,55))
                im.save(path)
                paths.append(path)
            start=time.monotonic()
            list(workers.map(run,paths))
            return time.monotonic()-start
        checkpoint()
        progress('合成图预热模型，不读取图库…')
        try:measure(1)
        except InterruptedError:raise
        except Exception as exc:
            progress('预热异常，保留串行 · '+str(exc))
            return 1
        return select_width(cfg,progress,checkpoint,measure)
