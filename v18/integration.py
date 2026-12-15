"""Run with PYTHONPATH pointing at the V18 remote-control checkout."""
import os,hashlib
from threading import RLock
from types import SimpleNamespace
from unittest.mock import MagicMock
from flask import Flask,request,abort
from playwright.sync_api import sync_playwright
from screen_live_v18 import install_screen
import build

host='https://pilot.example'
app=Flask(__name__)
app.testing=True
db=MagicMock()
cursor=db.return_value.__enter__.return_value.execute.return_value
cursor.fetchone.return_value={'token':'hash'}
cursor.fetchall.return_value=[{'id':1,'name':'Utrecht'}]
peer={'ws':SimpleNamespace(connected=True),'token':'hash'}
def auth(super_only):
    if not super_only or request.headers.get('Authorization')!='Bearer test':abort(403)
    return 'admin'
install_screen(app,db,lambda x:hashlib.sha256(x.encode()).hexdigest(),auth,host,{1:peer},RLock(),host,'test')
client=app.test_client()
def post(path,token,**kwargs):
    return client.post(path,base_url=host,headers={'Origin':host,'Authorization':'Bearer '+token,'X-Avantage-Request':'1'},**kwargs)
def route(r):
    path=r.request.url.removeprefix(host)
    if path=='/merkez.html':return r.fulfill(path=build.out/'merkez.html',content_type='text/html')
    if path.endswith('supabase.min.js'):
        return r.fulfill(content_type='application/javascript',body="""window.supabase={createClient:()=>({
        auth:{getSession:async()=>({data:{session:{user:{id:'u',email_confirmed_at:'ok'},access_token:'test'}}}),onAuthStateChange:()=>{}},
        from:()=>({select(){return this},eq(){return this},maybeSingle:async()=>({data:{role:'super_admin',active:true}})})
        })}""")
    if path=='/api/devices':return r.fulfill(json=[])
    if path.startswith('/api/v18/screen/'):
        res=client.post(path,base_url=host,headers=r.request.headers,data=r.request.post_data)
        return r.fulfill(status=res.status_code,body=res.data,content_type=res.content_type)
    r.abort()

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('CHROME'))
    page=browser.new_page()
    page.set_default_timeout(4000)
    page.route('**/*',route)
    page.goto(host+'/merkez.html')
    page.click('#viewer');page.click('#ask')
    page.wait_for_timeout(200)
    invite=peer['screen_invite']
    prefix='/agent/v18/screen/'+invite['sid']+'/'
    token=post(prefix+'claim',invite['ticket']).json['token']
    assert not page.is_visible('#liveImage')
    assert post(prefix+'allow',token,json={'allow':True}).status_code==204
    frame=page.screenshot(type='jpeg',quality=60)
    assert post(prefix+'frame',token,data=frame,content_type='image/jpeg').status_code==204
    page.wait_for_function("document.querySelector('#liveImage').naturalWidth>0")
    page.click('#finish');page.wait_for_timeout(150)
    assert post(prefix+'frame',token,data=frame,content_type='image/jpeg').status_code==410
    print('PASS Chromium to V18 Flask consent, JPEG and termination')
    browser.close()
