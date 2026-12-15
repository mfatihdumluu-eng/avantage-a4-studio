import os
from playwright.sync_api import sync_playwright
from pathlib import Path
import json,re,subprocess
import build
mock="""window.supabase={createClient:()=>({
 auth:{getSession:async()=>({data:{session:{user:{id:'fixture',email_confirmed_at:'ok'},access_token:'fixture'}}}),
 onAuthStateChange:f=>window.signout=()=>f('SIGNED_OUT')},
 from:t=>({select(){return this},eq(){return this},maybeSingle:async()=>({data:t==='studio_members'?{active:true,role:location.search.slice(1)}:{}})})
})}"""
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME'),args=['--no-sandbox'])
 p=b.new_page()
 p.set_default_timeout(2500)
 log=[]; errors=[]; frames=[]
 p.on('pageerror',lambda e: errors.append(str(e)))
 def route(r):
    url=r.request.url.split('?')[0];log.append(url)
    if url.endswith('supabase.min.js'):return r.fulfill(body=mock,content_type='application/javascript')
    if url.endswith('merkez.html'):return r.fulfill(path=build.out/'merkez.html',content_type='text/html')
    if url.endswith('/devices'):return r.fulfill(json=[dict(id=11,name='Utrecht',online=True)])
    if url.endswith('/request'):return r.fulfill(json={'id':'example'})
    if url.endswith('/view'):
        if frames:return r.fulfill(body=frames[0],content_type='image/png')
        return r.fulfill(status=204)
    if url.endswith('/stop'):return r.fulfill(json={})
    r.abort()
 p.route('**/*',route)
 for f in build.out.glob('*.html'):
    src=f.read_text()
    assert 'sskqgdvifsvzcaugbygy' not in src and 'railway.app' not in src
    for script in re.findall(r'<script>(.*?)</script>',src,re.S):
        subprocess.run(['node','--check'],input=script,text=True,check=True)
    print('PASS build',f.name)
 for role in ['warehouse_manager','user','unknown','admin','super_admin']:
    p.goto('http://localhost/merkez.html?'+role)
    p.wait_for_timeout(100)
    assert not errors,errors
    assert p.is_visible('#overview')==(role in ['admin','super_admin']),role
    assert p.is_visible('#studioLink')==(role not in ['unknown','warehouse_manager']),role
    assert p.is_visible('#viewer')==(role=='super_admin'),role
    if role in ['admin','super_admin']:
        assert p.locator('#stores article').count()==9 and '1 / 9' in p.inner_text('#summary'),p.inner_text('#summary')
    print('PASS access',role)
 p.click('#giftLink');p.fill('#countCards','50');p.click('#generate')
 codes=p.locator('#cards span').all_text_contents()
 assert len(set(codes))==50 and all(len(c)==13 and sum(int(d)*(1 if i%2==0 else 3) for i,d in enumerate(c))%10==0 for c in codes)
 print('PASS 50 barcode checksums')
 p.fill('#amount','-1');p.click('#generate');assert p.is_disabled('#printCards')
 print('PASS invalid amount')
 p.click('#viewer');p.click('#ask');p.wait_for_timeout(120)
 assert not p.is_visible('#liveImage') and any(u.endswith('/example/view') for u in log),log[-4:]
 print('PASS pending')
 p.evaluate("window.dispatchEvent(new Event('offline'))");p.wait_for_timeout(80)
 assert any(u.endswith('/example/stop') for u in log)
 print('PASS offline stop')
 frames.append(p.screenshot());p.click('#ask');p.wait_for_selector('#liveImage');assert p.locator('#liveImage').evaluate('(img)=>img.naturalWidth>0')
 p.click('#finish');assert not p.is_visible('#liveImage');print('PASS frame display and stop')
 p.select_option('#centerRoleSelect','user')
 assert not p.is_visible('#overview')
 print('PASS preview')
 p.evaluate('signout()');assert not p.is_visible('#content')
 print('PASS signout')
 for decision,result,ok in [(True,True,True),(False,True,True),(True,False,False),(False,None,False)]:
    assert p.evaluate("""async ([decision,result])=>{
      let called=false;
      try{await reviewPoster({rpc:async(name,args)=>{
       called=name==='studio_review_poster'&&args.p_id==='x'&&args.p_approve===decision;
       return {data:result,error:result===null?{message:'Yetki yok'}:null}
      }},'x',decision);return called}catch{return false}
    }""",[decision,result])==ok
    print('PASS review RPC',decision,result)
 src=(build.out/'studio-v18.html').read_text()
 functions='\n'.join(l for l in src.splitlines() if l.startswith(('function bankTerms','async function bankQuery')))
 assert p.evaluate("""async ()=>{const productDictionary=[],normProduct=x=>x.trim(),calls=[];
 const query={data:[],select(){return this},eq(){return this},order(k){calls.push(k);return this},range(a,b){calls.push(a,b);return this},or(){return this}};
 const sb={from:()=>query};
 """+functions+"""
 await bankQuery('!!!');await bankQuery('elma','approved',97,null,96);return calls}""")==['created_at','id',96,192]
 print('PASS media query')
 assert not errors,errors
 b.close()
