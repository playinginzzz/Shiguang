"""Model adapters accept one prompt and optional JPEG bytes, and return raw text."""
import base64
from legacy_rules import VISION_PROMPT

def ollama(cfg,prompt,img,request):
    msg={'role':'user','content':prompt}
    if img:
        msg['images']=[base64.b64encode(img).decode()]
    legacy=bool(img and prompt==VISION_PROMPT)
    opts={'temperature':0,'num_ctx':4096,'num_predict':320} if legacy else {'temperature':0,'num_predict':480}
    payload={'model':cfg['model'],'stream':False,'format':'json','think':False,'messages':[msg],'options':opts}
    options={'timeout':180} if legacy else {}
    if cfg.get('_cancel') is not None:options['cancel']=cfg['_cancel']
    answer=request('chat',payload,**options)
    return answer['message']['content']

