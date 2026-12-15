let generation=0, viewing=null, imageURL, refreshId=0;
function can(area){
 return actualCenterRole===$('centerRoleSelect').value && !$('content').hidden &&
 allowed({role:actualCenterRole,active:true},area);
}
function centerRole(role){
 generation++; stopStream();
 for(const id of ['live','gift'])$(id).hidden=true;
 for(const id of ['stores','cards','targets'])$(id).replaceChildren();
 $('printCards').disabled=true;
 $('overview').hidden=!can('dashboard')||!role;
 $('viewer').hidden=!can('screen')||!role;
 $('invoiceLink').hidden=!can('invoice')||!role;
 if(!$('overview').hidden)queueMicrotask(refreshStores);
}
async function refreshStores(){
 if(!can('dashboard'))return;
 const seq=++refreshId, epoch=generation;
 $('summary').textContent=' Güncelleniyor…';
 let rows=[];
 try{rows=await adminApi('/api/devices');if(!Array.isArray(rows))throw Error()}
 catch{rows=null}
 if(epoch!==generation||seq!==refreshId)return;
 const key=s=>String(s).toLowerCase().replace(/[^a-z0-9]/g,'');
 let online=0, matched=0;
 $('stores').replaceChildren(...branches.map((name,i)=>{
  const list=(rows||[]).filter(d=>Number(d.branch_id??d.branch)===i+1||
   (d.branch_id==null && d.branch==null && key(d.name)===key(name)));
  const n=list.filter(d=>d.online).length;
  matched+=list.length;if(n)online++;
  const card=ui('article');
  card.append(ui('small','ŞUBE '+String(i+1).padStart(2,'0')),ui('strong',name),
    ui('span',!rows?'Durum alınamadı':list.length?n+' / '+list.length+' çevrimiçi':'Cihaz eşleşmesi yok'));
  return card;
 }));
 $('summary').textContent=rows?' '+online+' / 9 şube çevrimiçi'+(rows.length>matched?' · '+(rows.length-matched)+' eşleşmeyen cihaz':''):' Bağlantı hatası';
}
$('reloadStores').onclick=refreshStores;
async function screenCall(path,body={},token){
 const r=await fetch('/api/v18/screen/'+path,{method:'POST',credentials:'omit',redirect:'error',
 headers:{Authorization:'Bearer '+token,'X-Avantage-Request':'1','Content-Type':'application/json'},
 body:JSON.stringify(body),signal:AbortSignal.timeout(5500),keepalive:path.endsWith('/stop')});
 if(!r.ok)throw Error();
 return r;
}
function stopStream(){
 const old=viewing; viewing=null;
 if(old?.id)screenCall(old.id+'/stop',{},old.token).catch(()=>{});
 $('liveImage').hidden=true;$('liveImage').removeAttribute('src');URL.revokeObjectURL(imageURL);
 $('ask').disabled=!$('targets').value;$('targets').disabled=false;
 $('signal').textContent='Oturum kapalı';
}
async function sessionToken(){
 const {data,error}=await sb.auth.getSession();
 if(error||!data.session||!can('screen'))throw Error();
 return data.session.access_token;
}
$('viewer').onclick=async()=>{
 if(!can('screen'))return;
 stopStream();const epoch=++generation;
 $('live').hidden=false;$('targets').replaceChildren();$('ask').disabled=true;
 try{
  const rows=await (await screenCall('devices',{},await sessionToken())).json();
  if(epoch!==generation||!can('screen'))return;
  $('targets').replaceChildren(...rows.map(d=>new Option(d.name,d.id)));
  $('ask').disabled=!rows.length;
  $('signal').textContent=rows.length?'Cihaz seçin':'Bağlı cihaz yok';
 }catch{$('signal').textContent='Cihazlara erişilemedi'}
};
$('ask').onclick=async()=>{
 if(viewing||!can('screen')||!$('targets').value||document.hidden)return;
 const v=viewing={};
 $('ask').disabled=$('targets').disabled=true;
 $('signal').textContent='Kullanıcı onayı bekleniyor…';
 try{
  v.token=await sessionToken();if(viewing!==v)return;
  v.id=(await (await screenCall('request',{device:Number($('targets').value)},v.token)).json()).id;
  if(!/^[a-zA-Z0-9_-]+$/.test(v.id||''))throw Error();
  if(viewing!==v){await screenCall(v.id+'/stop',{},v.token);return}
  while(viewing===v&&can('screen')){
   const r=await screenCall(v.id+'/view',{},v.token);
   if(r.status===200){
    const b=await r.blob();if(viewing!==v)return;
    if(!/^image\/(jpeg|png|webp)$/.test(b.type))throw Error();
    URL.revokeObjectURL(imageURL);$('liveImage').src=imageURL=URL.createObjectURL(b);
    $('liveImage').hidden=false;$('signal').textContent='● Canlı · Yalnızca görüntüleme';
   }
   await new Promise(done=>setTimeout(done,700));
  }
 }catch{if(viewing===v)stopStream()}
};
$('finish').onclick=stopStream;
for(const event of ['offline','pagehide'])addEventListener(event,stopStream);
document.addEventListener('visibilitychange',()=>{if(document.hidden)stopStream()});
$('giftLink').onclick=()=>{if(can('gift')){stopStream();$('gift').hidden=!$('gift').hidden}};
function testBarcode(){
 const digits='2'+Array.from(crypto.getRandomValues(new Uint32Array(11)),n=>n%10).join('');
 const code=digits+(10-[...digits].reduce((s,n,i)=>s+n*(i%2?3:1),0)%10)%10;
 const L='0001101 0011001 0010011 0111101 0100011 0110001 0101111 0111011 0110111 0001011'.split(' ');
 const invert=s=>s.replace(/[01]/g,c=>c==='1'?'0':'1');
 let bits='101';
 for(let i=1;i<=6;i++)bits+='LLGGLG'[i-1]==='L'?L[code[i]]:[...invert(L[code[i]])].reverse().join('');
 bits+='01010';
 for(let i=7;i<=12;i++)bits+=invert(L[code[i]]);
 bits+='101';
 const canvas=document.createElement('canvas');canvas.width=357;canvas.height=120;canvas.style.width='100%';
 const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,357,120);ctx.fillStyle='black';
 [...bits].forEach((b,i)=>{if(b==='1')ctx.fillRect(36+i*3,0,3,118)});
 return {code,canvas};
}
$('generate').onclick=()=>{
 if(!can('gift'))return;
 $('cards').replaceChildren();$('printCards').disabled=true;
 if(!['amount','countCards'].every(id=>$(id).value&&$(id).checkValidity())){
  $('cardStatus').textContent='1–500 € ve 1–50 adet seçin.';return
 }
 const seen=new Set();
 while(seen.size<Number($('countCards').value)){
  const {code,canvas}=testBarcode();if(seen.has(code))continue;seen.add(code);
  const el=ui('article');el.append(ui('strong','AVANTAGE · € '+$('amount').value),canvas,ui('span',code),ui('small','TEST · KASADA GEÇERSİZ'));
  $('cards').append(el);
 }
 $('cardStatus').textContent=seen.size+' test kartı hazır';$('printCards').disabled=false;
};
$('printCards').onclick=()=>{if(can('gift'))print()};
