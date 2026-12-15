// Browser-only test data. No Supabase credentials or store connections.
(()=>{
const key='v18-demo-v1',uid='demo',role=sessionStorage.demoRole||'super_admin';
function sample(name,color){
 const c=document.createElement('canvas');c.width=480;c.height=320;const ctx=c.getContext('2d');
 ctx.fillStyle='#fffbec';ctx.fillRect(0,0,480,320);ctx.fillStyle=color;ctx.beginPath();ctx.arc(240,130,94,0,Math.PI*2);ctx.fill();
 ctx.fillStyle='#243246';ctx.font='bold 30px sans-serif';ctx.textAlign='center';ctx.fillText(name,240,278);return c.toDataURL()
}
const user={id:uid,email:'demo@example.invalid',email_confirmed_at:'2026-12-15'};
const member={user_id:uid,role,active:true,username:'V18 Test'};
const initial={studio_members:[member],studio_media:['Elma','Portakal','Limon'].map((title,i)=>({id:i+1,title,name_tr:title,name_nl:['Appel','Sinaasappel','Citroen'][i],status:'approved',image_data:sample(title,['#bf283c','#ed8732','#efd036'][i])}))};
const get=()=>JSON.parse(sessionStorage.getItem(key)||'{}');
function from(table){
 let filters=[],one=false,op='read',value,start=0,end=Infinity;
 const chain=new Proxy({}, {get(_,m){
 if(m==='then')return (resolve,reject)=>{try{
 const db=get(),rows=table==='studio_members'?[member]:(db[table]??=initial[table]||[]);
 let data=rows.filter(x=>filters.every(f=>f(x)));
 if(['insert','upsert'].includes(op)){
 data=[value].flat().map(x=>({id:crypto.randomUUID(),created_at:new Date().toISOString(),...x}));
 for(const x of data){const old=rows.find(y=>y.id===x.id);if(old)Object.assign(old,x);else rows.unshift(x)}
 }
 if(op==='update')data.forEach(x=>Object.assign(x,value));
 if(op==='delete')db[table]=rows.filter(x=>!data.includes(x));
 if(op!=='read')sessionStorage.setItem(key,JSON.stringify(db));
 const count=data.length;data=data.slice(start,end);
 resolve({data:one?data[0]||null:data,count,error:null});
 }catch(e){reject(e)}};
 return (a,b)=>{
 if(['insert','update','upsert','delete'].includes(m)){op=m;value=a}
 if(m==='eq'||m==='is')filters.push(x=>x[a]==b);
 if(m==='in')filters.push(x=>b.includes(x[a]));
 if(m==='or'&&a.includes('ilike'))filters.push(x=>a.split(',').some(t=>{const [field,q]=t.split('.ilike.');return String(x[field]||'').toLowerCase().includes((q||'').replaceAll('%','').toLowerCase())}));
 if(m==='limit')end=a;if(m==='range'){start=a;end=b+1}
 if(m==='single'||m==='maybeSingle')one=true;return chain
 }
 }});
 return chain
}
const unsupported=async()=>({error:{message:'Bu servis test ortamına bağlı değil.'}});
window.supabase={createClient:()=>({from,auth:{
 getSession:async()=>({data:{session:{user,access_token:'demo'}}}),onAuthStateChange(){},
 signOut:async()=>{sessionStorage.demoRole='user';return {}},signInWithPassword:unsupported,updateUser:unsupported},
 functions:{invoke:unsupported},async rpc(name,args){
 if(name!=='studio_review_poster'||!['admin','super_admin'].includes(role))return unsupported();
 const {data}=await from('studio_designs').update({approval_status:args.p_approve?'approved':'rejected'}).eq('id',args.p_id).eq('approval_status','pending');
 return {data:!!data.length}
}})};
const realFetch=window.fetch;
let open=false,approved=false;
window.fetch=async(path,opts={})=>{
 if(!String(path).startsWith('/api/'))return realFetch(path,opts);
 const devices=branches.map((name,i)=>({id:i+1,name,online:i%4!==2,paired:true}));
 if(path==='/api/devices')return Response.json(devices);
 if(path==='/api/v18/screen/devices')return Response.json(devices.filter(d=>d.online));
 if(path==='/api/v18/screen/request'){
 open=true;approved=false;
 setTimeout(()=>{if(open)approved=confirm('TEST · Şube kullanıcısı rolünde örnek görüntü paylaşımını onaylıyor musunuz? Gerçek ekranınız kaydedilmez.');if(!approved)open=false},500);
 return Response.json({id:'demo'})
 }
 if(path.endsWith('/stop')){open=false;return new Response(null,{status:204})}
 if(path.endsWith('/view')){
 if(!open)return new Response(null,{status:410});
 if(!approved)return new Response(null,{status:204});
 const c=document.createElement('canvas');c.width=900;c.height=410;const ctx=c.getContext('2d');ctx.fillStyle='#0c2434';ctx.fillRect(0,0,900,410);ctx.fillStyle='#fbda59';ctx.font='bold 26px sans-serif';ctx.fillText('TEST   /   '+document.querySelector('#targets').selectedOptions[0].text,50,80);
 ctx.fillStyle='white';ctx.font='bold 78px sans-serif';ctx.fillText(new Date().toLocaleTimeString('tr-TR'),50,238);ctx.font='26px sans-serif';ctx.fillText('Örnek yayın · Gerçek mağaza bağlantısı yok',50,338);
 return new Response(await new Promise(r=>c.toBlob(r)),{headers:{'Content-Type':'image/png'}})
 }
 if(!opts.method)return Response.json(path.endsWith('/media')?{items:[]}:[]);
 return Response.json({error:'Test ortamında mağaza komutları kapalı.'},{status:403})
};
addEventListener('DOMContentLoaded',()=>{
 const bar=document.createElement('aside');bar.style='position:relative;z-index:10000;background:#ffdf72;color:#172734;font:600 13px system-ui;padding:9px;text-align:center';
 bar.innerHTML='<a href="merkez.html">İş Merkezi</a> · TEST · Örnek veriler · <select aria-label="Test rolü"><option value="super_admin">Super Admin</option><option value="admin">Admin</option><option value="user">Şube</option><option value="warehouse_manager">Depo</option></select> <button type="button">Testi sıfırla</button>';
 const selector=bar.querySelector('select');selector.value=role;
 selector.onchange=()=>{sessionStorage.demoRole=selector.value;sessionStorage.removeItem('avantage-center-preview');location.href='merkez.html'};
 bar.querySelector('button').onclick=()=>{sessionStorage.clear();location.href='merkez.html'};
 document.body.prepend(bar);
 const logout=document.getElementById('logout');if(logout)logout.hidden=true;
});
})();
