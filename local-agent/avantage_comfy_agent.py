#!/usr/bin/env python3
"""Loopback-only AVANTAGE bridge for fixed ComfyUI workflows and optional Activepieces events."""
import argparse, base64, hmac, json, secrets, time, uuid, threading, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlsplit
P=argparse.ArgumentParser()
P.add_argument('--origin',required=True,help='Exact AVANTAGE web origin, e.g. https://example.com')
P.add_argument('--comfy-port',type=int,default=8188)
P.add_argument('--model',default='RealESRGAN_x4plus.safetensors')
P.add_argument('--bg-model',default='birefnet.safetensors')
P.add_argument('--decor-model',default='sd_xl_base_1.0.safetensors')
A=P.parse_args()
WEBHOOK=os.environ.get('AVANTAGE_ACTIVEPIECES_WEBHOOK','').strip()
if WEBHOOK and (urlsplit(WEBHOOK).scheme!='https' or not urlsplit(WEBHOOK).hostname): P.error('Activepieces webhook must use HTTPS')
u=urlsplit(A.origin)
if u.scheme!='https' or not u.netloc or u.path or u.query or u.fragment or u.username: P.error('Use exact HTTPS origin without trailing slash')
TOKEN=secrets.token_urlsafe(24)
BASE='http://127.0.0.1:'+str(A.comfy_port)
LOCK=threading.Lock()
PROGRESS={'stage':'idle','percent':0,'job':None}
def progress(stage,percent,job=None):
    PROGRESS.update(stage=stage,percent=percent,job=job)
def call(path,data=None,ctype='application/json',raw=False):
    req=Request(BASE+path,data=data,headers={'Content-Type':ctype})
    with urlopen(req,timeout=45) as r:
        b=r.read(50*1024*1024+1)
    if len(b)>50*1024*1024: raise ValueError('ComfyUI result exceeds 50 MB')
    return b if raw else json.loads(b)
def models():
    return model_options('UpscaleModelLoader','model_name')
def model_options(node,key):
    value=call('/object_info/'+node)[node]['input']['required'][key]
    return value[1].get('options',[]) if value[0]=='COMBO' else value[0]
def notify(event,operation,job_id):
    if not WEBHOOK: return
    try:
        req=Request(WEBHOOK,data=json.dumps({'event':event,'operation':operation,'job_id':job_id,'source':'avantage-local-agent'}).encode(),headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=8) as response: response.read(1024)
    except Exception: print('Activepieces notification failed; local result unaffected',flush=True)
def upscale(b,operation='upscale'):
    if operation=='upscale' and A.model not in models(): raise ValueError('Upscale model missing: '+A.model)
    if operation=='remove-background' and A.bg_model not in model_options('LoadBackgroundRemovalModel','bg_removal_name'): raise ValueError('Background removal model missing: '+A.bg_model)
    if b.startswith(b'\x89PNG\r\n\x1a\n'): ext='png'; mime='image/png'
    elif b.startswith(b'\xff\xd8'): ext='jpg'; mime='image/jpeg'
    elif b[:4]==b'RIFF' and b[8:12]==b'WEBP': ext='webp'; mime='image/webp'
    else: raise ValueError('Only PNG, JPEG or WebP')
    name='avantage_'+uuid.uuid4().hex+'.'+ext
    boundary=uuid.uuid4().hex
    data=(f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'.encode()+b+f'\r\n--{boundary}--\r\n'.encode())
    uploaded=call('/upload/image',data,'multipart/form-data; boundary='+boundary)
    inp='/'.join(filter(None,[uploaded.get('subfolder'),uploaded['name']]))
    workflow={'1':{'class_type':'LoadImage','inputs':{'image':inp}},'2':{'class_type':'UpscaleModelLoader','inputs':{'model_name':A.model}},'3':{'class_type':'ImageUpscaleWithModel','inputs':{'upscale_model':['2',0],'image':['1',0]}},'4':{'class_type':'SaveImage','inputs':{'images':['3',0],'filename_prefix':'AVANTAGE/upscale'}}}
    if operation=='remove-background':
        workflow={'1':{'class_type':'LoadImage','inputs':{'image':inp}},'2':{'class_type':'LoadBackgroundRemovalModel','inputs':{'bg_removal_name':A.bg_model}},'3':{'class_type':'RemoveBackground','inputs':{'image':['1',0],'bg_removal_model':['2',0]}},'5':{'class_type':'InvertMask','inputs':{'mask':['3',0]}},'6':{'class_type':'JoinImageWithAlpha','inputs':{'image':['1',0],'alpha':['5',0]}},'4':{'class_type':'SaveImage','inputs':{'images':['6',0],'filename_prefix':'AVANTAGE/background'}}}
    return run_workflow(workflow)

def run_workflow(workflow):
    progress('submitting',20)
    job=call('/prompt',json.dumps({'prompt':workflow,'client_id':uuid.uuid4().hex}).encode())['prompt_id']
    progress('queued',30,job)
    until=time.monotonic()+900
    while time.monotonic()<until:
        h=call('/history/'+job).get(job)
        if not h:
            try:
                q=call('/queue')
                if any(len(x)>1 and x[1]==job for x in q.get('queue_running',[])): progress('running',50,job)
                elif any(len(x)>1 and x[1]==job for x in q.get('queue_pending',[])): progress('queued',30,job)
            except Exception: pass
        if h:
            if h.get('status',{}).get('status_str')=='error': raise ValueError('ComfyUI execution failed; inspect ComfyUI queue')
            images=h.get('outputs',{}).get('4',{}).get('images',[])
            if images:
                progress('downloading',90,job)
                im=images[0]
                return call('/view?'+urlencode({k:im[k] for k in ('filename','subfolder','type')}),raw=True)
            if h.get('status',{}).get('completed'): raise ValueError('No image returned')
        time.sleep(2)
    raise ValueError('ComfyUI timeout; job may still be running')
def decor_ready():
    try: return A.decor_model in model_options('CheckpointLoaderSimple','ckpt_name')
    except Exception: return False
def decorate(data):
    if not decor_ready(): raise ValueError('SDXL model missing: '+A.decor_model)
    terms=json.loads(data).get('ingredients','')
    if not isinstance(terms,str) or not terms.strip() or len(terms)>300: raise ValueError('Ingredients required (max 300 characters)')
    positive='High-end supermarket packshot photography, eye-level front view, pure white seamless studio background and white tabletop, realistic small food styling props: '+terms+'. A compact cluster at the bottom left and another at the bottom right, resting on the same horizontal white tabletop, props confined to the lowest quarter of the square, modest scale, sparse composition, soft natural contact shadows, realistic food texture. Entire upper three quarters and center must be empty pure white. No product, no packaging, no letters.'
    negative='text, logo, watermark, packaging, bottle, box, plate, overhead view, flat lay, scattered repeating objects, oversized vegetables, dark or gray background, horizon line, objects in upper area, clutter, illustration, cartoon, CGI, artificial plastic food'
    workflow={
      '1':{'class_type':'CheckpointLoaderSimple','inputs':{'ckpt_name':A.decor_model}},
      '2':{'class_type':'CLIPTextEncode','inputs':{'clip':['1',1],'text':positive}},
      '3':{'class_type':'CLIPTextEncode','inputs':{'clip':['1',1],'text':negative}},
      '5':{'class_type':'EmptyLatentImage','inputs':{'width':1024,'height':1024,'batch_size':1}},
      '6':{'class_type':'KSampler','inputs':{'model':['1',0],'positive':['2',0],'negative':['3',0],'latent_image':['5',0],'seed':secrets.randbits(48),'steps':25,'cfg':6,'sampler_name':'euler','scheduler':'normal','denoise':1}},
      '7':{'class_type':'VAEDecode','inputs':{'samples':['6',0],'vae':['1',2]}},
      '4':{'class_type':'SaveImage','inputs':{'images':['7',0],'filename_prefix':'AVANTAGE/decor'}}
    }
    return run_workflow(workflow)
class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        return self.headers.get('Host')=='127.0.0.1:8765' and self.headers.get('Origin')==A.origin
    def headers_out(self,code,kind):
        self.send_response(code)
        if self.allowed():
            self.send_header('Access-Control-Allow-Origin',A.origin)
            self.send_header('Access-Control-Allow-Private-Network','true')
            self.send_header('Access-Control-Allow-Headers','Content-Type, X-Avantage-Token')
            self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type',kind)
        self.end_headers()
    def reply(self,code,obj):
        self.headers_out(code,'application/json'); self.wfile.write(json.dumps(obj).encode())
    def auth(self):
        return self.allowed() and hmac.compare_digest(self.headers.get('X-Avantage-Token',''),TOKEN)
    def do_OPTIONS(self):
        self.headers_out(204 if self.allowed() else 403,'text/plain')
    def do_GET(self):
        if not self.auth(): return self.reply(403,{'error':'Origin or token rejected'})
        if self.path=='/progress': return self.reply(200,dict(PROGRESS))
        if self.path!='/health': return self.reply(404,{'error':'Unknown path'})
        try: self.reply(200,{'ready':A.model in models(),'model':A.model,'background_ready':A.bg_model in model_options('LoadBackgroundRemovalModel','bg_removal_name'),'activepieces_configured':bool(WEBHOOK),'decor_ready':decor_ready()})
        except Exception as e: self.reply(503,{'error':str(e)})
    def do_POST(self):
        if not self.auth(): return self.reply(403,{'error':'Origin or token rejected'})
        if self.path not in ('/upscale','/remove-background','/decorate'): return self.reply(404,{'error':'Unknown path'})
        if not LOCK.acquire(False): return self.reply(409,{'error':'Local agent is busy'})
        operation=self.path[1:]; job_id=uuid.uuid4().hex
        progress('checking',10)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=20*1024*1024: raise ValueError('Image limit 20 MB')
            if operation=='decorate' and n>4096: raise ValueError('Prompt too large')
            result=decorate(self.rfile.read(n)) if operation=='decorate' else upscale(self.rfile.read(n),operation)
            if operation!='decorate': threading.Thread(target=notify,args=('image.processed',operation,job_id),daemon=True).start()
            progress('complete',100)
            self.headers_out(200,'image/png'); self.wfile.write(result)
        except Exception as e:
            progress('error',0)
            self.reply(502,{'error':str(e)})
        finally: LOCK.release()
print('AVANTAGE Local Agent: http://127.0.0.1:8765',flush=True)
print('Browser token (valid until restart): '+TOKEN,flush=True)
ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
