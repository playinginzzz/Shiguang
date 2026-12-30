import base64, datetime, io, json, os, re, subprocess, tempfile, urllib.request
import urllib.error, time, threading, sys
from pathlib import Path
from contextlib import contextmanager
from PIL import Image, ImageOps
from legacy_rules import VISION_PROMPT, classify_result, normalize_labels

DEFAULT='qwen3-vl:4b-instruct'
RECIPE='旧版九类 · Ollama · 08bbefbc572c'

def migrate_settings(cfg):
    """Normalize app preferences or a resumed job without touching model files."""
    cfg['engine']='Ollama'
    if not isinstance(cfg.get('model'),str) or not cfg['model'].strip():
        cfg['model']=DEFAULT
    cfg.setdefault('autostart',True)
    for name in ('cli','gguf','proj','device','level','depth','learn','strictLegacy','broadDefault','policy'):
        cfg.pop(name,None)
    return cfg

_startup=threading.Lock()
_service=None

class Offline(ConnectionError):
    pass

@contextmanager
def _local_response(path,body,timeout,cancel):
    """Cancel only this request. The local service may be shared with other apps."""
    import http.client,socket
    if cancel.is_set():raise InterruptedError('已取消请求')
    connection=http.client.HTTPConnection('127.0.0.1',11434,timeout=timeout)
    finished=threading.Event()
    try:
        connection.connect()
        sock=connection.sock
        def interrupt():
            while not finished.wait(.15):
                if cancel.is_set():
                    try:sock.shutdown(socket.SHUT_RDWR)
                    except OSError:pass
                    return
        threading.Thread(target=interrupt,daemon=True).start()
        connection.request('POST','/api/'+path,json.dumps(body).encode(),{'Content-Type':'application/json'})
        with connection.getresponse() as response:
            if response.status!=200:
                detail=response.read(4096).decode('utf8','replace')
                try:detail=json.loads(detail).get('error',detail)
                except ValueError:pass
                raise ValueError(f'Ollama 返回 {response.status}，{detail}')
            yield response
    except (OSError,http.client.HTTPException) as exc:
        if cancel.is_set():raise InterruptedError('已取消请求') from exc
        raise Offline('本机 Ollama 连接中断，请重试。') from exc
    finally:
        finished.set()
        connection.close()

def request(path,body=None,stream=False,timeout=300,cancel=None):
    if path=='chat':
        # Even a local endpoint can route a cloud alias to a remote server.
        name=body['model']
        validate_name(name)
        verify_local(name,request('show',{'model':name},timeout=15,cancel=cancel))
    if cancel is not None:
        response=_local_response(path,body,timeout,cancel)
        if stream:return response
        with response as data:return json.load(data)
    req=urllib.request.Request('http://127.0.0.1:11434/api/'+path,
        json.dumps(body).encode() if body else None,{'Content-Type':'application/json'})
    try:
        resp=urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=timeout)
    except urllib.error.HTTPError as e:
        try:message=json.loads(e.read()).get('error',e.reason)
        except ValueError:message=e.reason
        raise ValueError(f'Ollama 返回 {e.code}：{message}') from e
    except (urllib.error.URLError,TimeoutError,ConnectionError) as e:
        raise Offline('无法连接本机 Ollama（127.0.0.1:11434），请在「模型管理」中启动并重试。') from e
    if stream:
        return resp
    with resp:
        return json.load(resp)

def ollama_executable():
    candidates=[Path(os.environ[k])/rel/'ollama.exe' for k,rel in
                [('LOCALAPPDATA','Programs/Ollama'),('ProgramFiles','Ollama'),
                 ('USERPROFILE','AppData/Local/Programs/Ollama')] if os.environ.get(k)]
    return next((p for p in candidates if p.is_file()),None)

def network_hint():
    app='已检测到 HTTPS_PROXY' if os.environ.get('HTTPS_PROXY') else '未检测到 HTTPS_PROXY'
    if _service is not None and _service.poll() is None:
        source='拾光启动时'+_service_proxy
    else:source='已有服务的代理设置无法从拾光确认'
    return f'本机识图直连。联网下载由 Ollama 负责。拾光环境{app}，{source}。'

def download_issue(exc):
    # Never relay arbitrary server output, signed URLs, proxy credentials or tokens.
    text=str(exc).lower()
    if 'redirect target not allowed' in text or '198.18.' in text or '198.19.' in text:
        return 'Ollama 拒绝了下载重定向。可能是代理 Fake-IP 或非公网解析。请保留安全校验，让下载域名使用真实 DNS 解析，再重试。'
    if '不支持图片' in text or '云端' in text:
        return '该模型不支持图片或指向云端，请选择本地视觉模型。'
    if 'certificate' in text or 'x509' in text:
        return '证书校验失败，请检查网络和代理证书，勿关闭安全校验。'
    if 'manifest' in text and ('not found' in text or 'does not exist' in text or '404' in text):
        return '未找到该模型，请核对官方完整名称和版本。'
    if 'space' in text or '磁盘' in text:return '请检查 Ollama 模型目录的磁盘空间。'
    return '请检查本机 Ollama 是否运行、网络和服务的 HTTPS_PROXY，再重试。'

_service_proxy='沿用原环境'

def connect(start=True,temporary_proxy=None):
    """Reuse a running endpoint. Only launch the installed local service on demand."""
    global _service,_service_proxy
    with _startup:
        try:return request('tags',timeout=3)['models']
        except Offline as exc:
            if not start:raise
            reason=getattr(exc.__cause__,'reason',exc.__cause__)
            if temporary_proxy is not None and not isinstance(reason,ConnectionRefusedError):
                raise Offline('尚不能确认本机服务已停止，未启动新服务。请先刷新连接状态。') from None
        exe=ollama_executable()
        if not exe:
            raise Offline('未找到 Ollama。请安装或手动启动 Ollama，再点击「一键配置」。')
        if _service is None or _service.poll() is not None:
            env=dict(os.environ,OLLAMA_HOST='127.0.0.1:11434')
            if temporary_proxy is not None:
                from urllib.parse import urlsplit
                try:
                    url=urlsplit(temporary_proxy)
                    port=url.port
                except ValueError:
                    raise ValueError('代理地址格式无效，请检查主机和端口。') from None
                if (url.scheme not in ('http','https') or not url.hostname or not port or
                    url.username is not None or url.path not in ('','/') or url.query or url.fragment
                    or any(ch.isspace() for ch in temporary_proxy)):
                    raise ValueError('请填写不含账号、密码或路径的代理地址，例如 http://127.0.0.1:端口')
                env['HTTPS_PROXY']=temporary_proxy
            if hasattr(sys,'_MEIPASS'):
                env['PATH']=os.pathsep.join(x for x in env.get('PATH','').split(os.pathsep) if not x.startswith(sys._MEIPASS))
            _service=subprocess.Popen([str(exe),'serve'],env=env,cwd=exe.parent,
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            _service_proxy='使用了临时 HTTPS_PROXY' if temporary_proxy else '沿用原环境'
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            time.sleep(.35)
            try:return request('tags',timeout=1)['models']
            except Offline:
                if _service.poll() is not None:break
        raise Offline('Ollama 启动失败。请检查 11434 端口或手动打开 Ollama 后重试。')

def validate_name(name):
    if not re.fullmatch(r'(?:[a-zA-Z0-9_][a-zA-Z0-9_.-]*/)?[a-zA-Z0-9_][a-zA-Z0-9_.-]*(?::[a-zA-Z0-9_][a-zA-Z0-9_.-]*)?',name) or '..' in name:
        raise ValueError('请输入准确的 Ollama 模型名，例如 '+DEFAULT)
    if re.search(r'(^|[-:/._])cloud($|[-:/._])',name,re.I):
        raise ValueError('仅支持在本机运行的模型，请勿选择云端模型。')

def verify_local(name,info):
    validate_name(name)
    if info.get('remote_host') or info.get('remote_model') or info.get('remote') or info.get('cloud'):
        raise ValueError('该模型指向云端，已禁止使用。')

def inventory(start=False,cancel=None):
    rows=[]
    for tag in connect(start):
        if cancel and cancel.is_set():raise InterruptedError('已取消检测')
        name=tag['name']
        item=dict(name=name,size=tag.get('size'),quant=(tag.get('details') or {}).get('quantization_level'),vision=False,error='')
        try:
            verify_local(name,tag)
            info=request('show',{'model':name},timeout=15,cancel=cancel)
            verify_local(name,info)
            item['quant']=(info.get('details') or {}).get('quantization_level') or item['quant']
            item['vision']='vision' in info.get('capabilities',[])
        except ValueError as exc:item['error']=str(exc)
        rows.append(item)
    return rows

def select_local(rows,preferred):
    names=[r['name'] for r in rows if r['vision']]
    if any(n in names for n in (preferred,preferred+':latest')):return preferred
    if any(r['error'] and r['name'] in (preferred,preferred+':latest') for r in rows):return ''
    return DEFAULT if DEFAULT in names else next(iter(names),'')

def models(cancel=None):
    rows=inventory(True,cancel)
    names=[r['name'] for r in rows if r['vision']]
    errors=[r['error'] for r in rows if r['error']]
    if not names and errors:raise ValueError(errors[0])
    return names

def setup_ollama(cfg,progress,cancel):
    progress('正在连接本机 Ollama 并检查视觉模型…')
    names=models(cancel)
    if cancel.is_set():raise InterruptedError('已取消检测')
    if not names:
        return [],'本机服务已连接，未找到可用视觉模型。请到「模型下载」下载视觉模型。'
    selected=next((n for n in (cfg['model'],cfg['model']+':latest',DEFAULT) if n in names),None)
    if not selected:
        return names,'服务已连接。请选择已有视觉模型后点击「测试识别」，或下载推荐模型。'
    progress('正在用合成图测试 '+selected+'，首次加载可能需要几十秒…')
    ordered=[selected]+[n for n in names if n!=selected]
    try:
        result=test_model(selected,dict(cfg,model=selected,engine='Ollama',_cancel=cancel))
    except InterruptedError:raise
    except (OSError,ValueError,KeyError,TypeError) as exc:
        return ordered,f'{selected} 测试失败，请重试或切换视觉模型。{exc}'
    return ordered,f'发现 {len(names)} 个视觉模型 · '+result+'。点击「保存设置」应用。'

def preflight(cfg):
    validate_name(cfg['model'])
    tags=connect(cfg.get('autostart',True))
    available={m['name'] for m in tags}
    for tag in tags:
        if tag['name'] in (cfg['model'],cfg['model']+':latest'):verify_local(tag['name'],tag)
    if cfg['model'] not in available and cfg['model']+':latest' not in available:
        raise ValueError('Ollama 已连接，未安装 '+cfg['model']+'。请在模型管理中选择已有模型或下载。')
    info=request('show',{'model':cfg['model']},timeout=20)
    verify_local(cfg['model'],info)
    if 'vision' not in info.get('capabilities',[]):
        raise ValueError('该模型不支持图片，请选择视觉模型。')

def pull(model,progress,cancel=None):
    validate_name(model)
    try:return _pull(model,progress,cancel)
    except InterruptedError:raise InterruptedError('已取消下载') from None
    except Exception as exc:
        if cancel and cancel.is_set():return '已停止下载'
        raise ValueError('下载或验证失败 · '+download_issue(exc)) from None

def _pull(model,progress,cancel=None):
    cancel=cancel or threading.Event()
    for attempt in range(3):
        if cancel.is_set():return '已停止下载'
        try:
            installed={m['name'] for m in connect(False)}
            if model in installed or model+':latest' in installed:
                preflight(dict(model=model,autostart=False))
                return '已安装 · '+model+'，已验证视觉能力，无需再次下载'
            samples={}
            with request('pull',{'model':model},True,timeout=45,cancel=cancel) as data:
                for line in data:
                    if cancel.is_set():return '已停止下载'
                    x=json.loads(line)
                    if 'error' in x:raise ValueError(x['error'])
                    if x.get('status')=='success':
                        progress('正在核对本机视觉模型…')
                        preflight(dict(engine='Ollama',model=model,autostart=False))
                        return '下载完成 · '+model+'，已验证视觉能力，请返回 Ollama 页测试识别'
                    total=x.get('total')
                    status=x.get('status','')
                    phase=('正在下载模型文件' if status.startswith('pulling') else
                           '正在校验模型' if status.startswith('verifying') else '正在准备模型')
                    if total:
                        done=x.get('completed',0)
                        now=time.monotonic()
                        key=x.get('digest','')
                        since,base=samples.setdefault(key,(now,done))
                        rate=(done-base)/max(.001,now-since)/1048576
                        phase+=f' · 当前文件 {100*done/total:.1f}% · {done/1048576:.0f}/{total/1048576:.0f} MB'
                        if now>since and rate>0:phase+=f' · {rate:.1f} MB/s'
                    progress(phase)
                raise Offline('下载中断，请稍后重试')
        except (OSError,urllib.error.URLError) as e:
            if cancel.is_set():return '已停止下载'
            if attempt==2:raise Offline('下载中断，请检查网络后重新下载。'+str(e)) from e
            progress(f'连接中断，正在重试 {attempt+1}/2')
            if cancel.wait(2**attempt):return '已停止下载'

def prepare_image(path,legacy=False):
    """Keep original small files and the original RGB/resize/JPEG order for the nine classes."""
    with Image.open(path) as im:
        if legacy:
            if max(im.size)<=1024:return Path(path).read_bytes()
            frame=im.convert('RGB')
        else:
            frame=ImageOps.exif_transpose(im)
        frame.thumbnail((1024,1024))
        buf=io.BytesIO()
        frame.convert('RGB').save(buf,format='JPEG',quality=85 if legacy else 88)
        return buf.getvalue()

def infer(cfg,prompt,path=None):
    legacy=bool(path and prompt==VISION_PROMPT)
    img=prepare_image(path,legacy) if path else None
    import model_backends
    raw=model_backends.ollama(cfg,prompt,img,request)
    if legacy:
        try:return json.loads(raw)
        except (TypeError,ValueError) as exc:
            raise ValueError('九类识别需要完整 JSON，模型未返回有效的描述和标签') from exc
    # Keep the last complete outer object, skipping nested label dictionaries and echoed examples.
    decoder=json.JSONDecoder()
    result=None
    offset=0
    while (start:=raw.find('{',offset))>=0:
        try:
            result,end=decoder.raw_decode(raw,start)
            offset=end
        except ValueError:
            offset=start+1
    if result is not None:return result
    raise ValueError('模型未返回有效 JSON')

def test_model(name,cfg=None):
    from PIL import ImageDraw
    cfg=cfg or {'engine':'Ollama','model':name}
    preflight(cfg)
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'sample.png'
        img=Image.new('RGB',(480,320),'green')
        ImageDraw.Draw(img).ellipse((150,70,330,250),fill='red')
        img.save(path)
        result=infer(cfg,'仅输出 JSON，字段 description 用一句中文描述背景颜色、中央图形的形状和颜色。',path)
        text=result.get('description','').strip()
        if not text:raise ValueError('模型未返回测试图描述。')
        elapsed=time.monotonic()-start
        cfg['_device']='Ollama · 设备未知'
        try:
            for model in request('ps',timeout=3)['models']:
                if model['name'] in (name,name+':latest') and 'size_vram' in model:
                    used=model['size_vram']
                    cfg['_device']=f'GPU 显存 {used/2**30:.1f} GB' if used else 'CPU'
        except Exception:pass
        return f"{cfg['_device']} · {elapsed:.1f} 秒 · {text}"

def recognize(lib,i,cfg,result=None):
    import catalog_details as details
    row=details.get(lib,i)
    cached=cfg.get('reuse') and not cfg.get('force') and details.identified(row)
    model=cfg.get('model') or DEFAULT
    if cached:
        if cfg.get('only'):return
        saved=lib.rows('select category,weights from recognition where pid=? and h=? and legacy=1',i,row['h'])
        if (not saved or row['recipe'] not in (RECIPE,'旧版九类 · 原版输入')
                or row['backend']!='Ollama' or row['model']!=model):
            job=getattr(lib.context,'job',None)
            lib.sql("update items set status='跳过',reused=0,error='已保留其他识别版本，右键重新识别可更新' where job=? and pid=?",job,i)
            return
        c=saved[0]['category']
        description=row['descr']
        try:weights=normalize_labels(json.loads(saved[0]['weights'] or '{}'))
        except (TypeError,ValueError):weights={}
    else:
        if result is None:result=infer(cfg,VISION_PROMPT,row['path'])
        try:
            description,tags,labels=classify_result(result,Path(row['path']).name)
            weights=normalize_labels(result.get('labels'))
        except (KeyError,TypeError,ValueError) as exc:
            raise ValueError('视觉模型没有返回有效的描述和标签，请重试') from exc
        c=labels[0]
    # A refresh replaces an unconfirmed suggestion, never the confirmed album or file.
    pending=row['state'] in ('待确认','新分类')
    suggest=not row['protected'] and (not cfg.get('only') or pending)
    if suggest:
        points=round(weights.get(c,0))
        state='待确认' if points<60 or c in lib.cats() else '新分类'
        reason='旧版九类 · '+c+' · '+(f'模型权重 {points}/100' if points else '按旧版类别或关键词判断')
        if cached:reason='复用识别结果 · '+reason
    if not cached and cfg.get('reuse'):
        from photo_files import checked
        checked(Path(row['path']),row['h'])
    with lib.lock,lib.db:
        lib.sql('begin')
        projected=row['tags']
        if not cached:
            projected=details.record(lib,row,tags,description,'Ollama',RECIPE)
            lib.sql('insert or replace into recognition(pid,h,category,legacy,weights,basis) values(?,?,?,?,?,?)',
                    i,row['h'],c,1,json.dumps(weights,ensure_ascii=False),'旧版九类 · '+c)
        if suggest:
            if not cfg.get('only'):
                lib.sql('insert or replace into proposals(pid,job) values(?,?)',i,getattr(lib.context,'job',None))
            lib.sql("update photos set descr=?,tags=?,suggest=?,state=?,model=?,note='' where id=?",
                description,projected,c,state,model,i)
            lib.sql("insert or replace into decisions values(?,?,?)",i,points,reason)
        else:
            lib.sql("""update photos set descr=?,tags=?,model=?,state=case when state in ('未识别','异常') then '已识别' else state end where id=?""",
                    description,projected,model,i)
        lib.complete_item(dict(batch=getattr(lib.context,'job',None),pid=i))

def search(cfg,q):
    preflight(cfg)
    from photo_search import parse
    return parse(q,lambda prompt:infer(cfg,prompt))

def query_photos(cfg,q):
    """Keep search useful with no downloaded model or when generation fails."""
    from photo_search import offline
    try:
        return search(cfg,q),'AI 搜索'
    except (Offline,ValueError,KeyError,TypeError,OSError,subprocess.TimeoutExpired) as exc:
        if cfg.get('_cancel') and cfg['_cancel'].is_set():raise InterruptedError('搜索已取消') from exc
        if '日期无效' in str(exc):raise
        return offline(q),'本地解析（模型未响应或结果不可用）'
