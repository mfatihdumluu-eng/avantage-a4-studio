import {createClient} from 'https://esm.sh/@supabase/supabase-js@2.49.4';
const allowed=new Set(['https://avantage-depo-siparis-dev.vercel.app','https://avantage-depo-siparis-dev-fatihs-projects-2b0a159d.vercel.app','https://mfatihdumluu-eng.github.io']);
const headersFor=(req:Request)=>({'Access-Control-Allow-Origin':allowed.has(req.headers.get('origin')||'')?req.headers.get('origin')!:'https://avantage-depo-siparis-dev-fatihs-projects-2b0a159d.vercel.app','Vary':'Origin','Access-Control-Allow-Headers':'authorization, apikey, content-type, x-client-info','Access-Control-Allow-Methods':'POST, OPTIONS','Content-Type':'application/json','Cache-Control':'no-store'});
const permissionKeys=['catalog','bulk_import','place_orders','review_orders','view_all_orders','send_messages','reply_messages'];
function parsePermissions(v:unknown){if(!v||typeof v!=='object'||Array.isArray(v))throw Error('Yetkiler geçersiz');const obj=v as Record<string,unknown>;if(Object.keys(obj).some(k=>!permissionKeys.includes(k))||permissionKeys.some(k=>typeof obj[k]!=='boolean'))throw Error('Tüm yetkiler açık veya kapalı olmalı');return Object.fromEntries(permissionKeys.map(k=>[k,obj[k]]))}
const branches=['Dordrecht Wielwijk','Dordrecht Merwedepolder Oost','Schiedam','Utrecht','Breda','Bergen op Zoom','Gorinchem','Tilburg','Eindhoven'];
Deno.serve(async(req:Request)=>{
const headers=headersFor(req);const reply=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status,headers});
if(req.method==='OPTIONS')return new Response(null,{headers});if(req.method!=='POST')return reply({error:'Geçersiz istek'},405);
try{const db=createClient(Deno.env.get('SUPABASE_URL')!,Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!,{auth:{persistSession:false,autoRefreshToken:false}});const token=req.headers.get('authorization')?.replace(/^Bearer /i,'');if(!token)return reply({error:'Giriş gerekli'},401);
const {data:{user},error:authError}=await db.auth.getUser(token);if(authError||!user)return reply({error:'Oturum doğrulanamadı. Çıkış yapıp yeniden giriş yapın.'},401);if(user.email?.toLowerCase()!=='mfatihdumluu@gmail.com'||!user.email_confirmed_at)return reply({error:'Bu işlem doğrulanmış Super Admin hesabını gerektirir.'},403);
const {data:owner}=await db.from('studio_members').select('role,active,warehouse_deleted_at').eq('user_id',user.id).maybeSingle();if(!owner?.active||owner.warehouse_deleted_at||owner.role!=='super_admin')return reply({error:'Yetkiniz yok'},403);
const b=await req.json();
if(b.action==='switchSession'){
const id=String(b.user_id||'');if(!/^[0-9a-f-]{36}$/i.test(id)||id===user.id)return reply({error:'Geçerli farklı bir kullanıcı seçin.'},400);
const {data:target,error:targetError}=await db.from('studio_members').select('user_id,username,role,active,warehouse_deleted_at').eq('user_id',id).maybeSingle();
if(targetError||!target?.active||target.warehouse_deleted_at||!['user','warehouse_manager','admin'].includes(target.role))return reply({error:'Bu kullanıcıya geçiş yapılamaz.'},403);
const {data:account,error:accountError}=await db.auth.admin.getUserById(id);
if(accountError||!account.user?.email||account.user.app_metadata?.warehouse_account!==true||!account.user.email_confirmed_at)return reply({error:'Yalnızca aktif depo sistemi hesaplarına geçilebilir.'},403);
const {data:link,error:linkError}=await db.auth.admin.generateLink({type:'magiclink',email:account.user.email});
if(linkError||!link?.properties?.hashed_token||link.user?.id!==id)return reply({error:'Güvenli kullanıcı oturumu oluşturulamadı. '+(linkError?.message||'')},500);
const anon=createClient(Deno.env.get('SUPABASE_URL')!,Deno.env.get('SUPABASE_ANON_KEY')!,{auth:{persistSession:false,autoRefreshToken:false,detectSessionInUrl:false}});
const {data:verified,error:verifyError}=await anon.auth.verifyOtp({token_hash:link.properties.hashed_token,type:'email'});
if(verifyError||!verified.session||verified.user?.id!==id)return reply({error:'Kullanıcı oturumu doğrulanamadı. '+(verifyError?.message||'')},500);
const raw=verified.session.access_token.split('.')[1];const payload=JSON.parse(atob(raw.replace(/-/g,'+').replace(/_/g,'/').padEnd(Math.ceil(raw.length/4)*4,'=')));
if(!payload.session_id){await anon.auth.signOut({scope:'local'});return reply({error:'Oturum denetim kaydı oluşturulamadı.'},500)}
const {data:audit,error:auditError}=await db.from('warehouse_delegation_audit').insert({actor_id:user.id,target_id:id,target_username:target.username||id,target_role:target.role,auth_session_id:payload.session_id}).select('id').single();
if(auditError||!audit){await anon.auth.signOut({scope:'local'});return reply({error:'Oturum denetim kaydı oluşturulamadı.'},500)}
return reply({ok:true,audit_id:audit.id,access_token:verified.session.access_token,refresh_token:verified.session.refresh_token,target:{id,username:target.username,role:target.role}});
}
if(b.action==='endSwitch'){const id=String(b.audit_id||'');if(!/^[0-9a-f-]{36}$/i.test(id))return reply({error:'Geçersiz oturum'},400);const {error}=await db.from('warehouse_delegation_audit').update({ended_at:new Date().toISOString()}).eq('id',id).eq('actor_id',user.id).is('ended_at',null);if(error)return reply({error:'Oturum kaydı güncellenemedi.'},500);return reply({ok:true})}

if(b.action==='list'){const {data,error}=await db.from('studio_members').select('user_id,role,active,username,warehouse_branch,warehouse_deleted_at,warehouse_permissions,created_at').in('role',['user','warehouse_manager','admin','super_admin']).is('warehouse_deleted_at',null).order('created_at',{ascending:false}).limit(300);if(error)throw error;return reply({ok:true,list:data})}
if(b.action==='create'){const username=String(b.username||'').trim().toLowerCase(),password=String(b.password||''),role=String(b.role||''),branch=role==='user'?String(b.branch||''):null,emailInput=String(b.email||'').trim().toLowerCase();
if(!/^[a-z0-9._-]{3,64}$/.test(username))return reply({error:'Kullanıcı adı 3–64 karakter; a-z, 0-9, nokta, tire ve alt çizgi.'});if(password.length<12||password.length>128)return reply({error:'Şifre 12–128 karakter olmalı.'});if(!['user','warehouse_manager','admin'].includes(role)|| (role==='user'&&!branches.includes(branch!)))return reply({error:'Geçerli rol ve market seçin.'});
if(emailInput&&(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailInput)||emailInput.length>254||emailInput==='mfatihdumluu@gmail.com'))return reply({error:'Geçerli farklı bir e-posta girin.'});
const {data:exists,error:look}=await db.from('studio_members').select('user_id').ilike('username',username.replace(/([_%\\])/g,'\\$1')).is('warehouse_deleted_at',null).limit(1);if(look)throw look;if(exists?.length)return reply({error:'Bu kullanıcı adı zaten kullanımda.'});
const permissions=b.permissions==null?null:parsePermissions(b.permissions);const email=emailInput||crypto.randomUUID()+'@warehouse.avantage.invalid';
const {data:newUser,error}=await db.auth.admin.createUser({email,password,email_confirm:true,app_metadata:{warehouse_account:true}});if(error||!newUser.user)return reply({error:error?.message||'Hesap oluşturulamadı.'});
const {error:me}=await db.from('studio_members').insert({user_id:newUser.user.id,role,active:true,username,warehouse_branch:branch,warehouse_permissions:permissions});
if(me){await db.auth.admin.deleteUser(newUser.user.id);return reply({error:'Üye kaydı oluşturulamadı: '+me.message})}return reply({ok:true});
}
if(!['disable','enable','delete','rename','resetPassword','setPermissions'].includes(b.action))return reply({error:'Geçersiz işlem'},400);
const id=String(b.user_id||'');if(id===user.id||!id)return reply({error:'Super Admin hesabı korunuyor.'});
const {data:target,error:targetError}=await db.from('studio_members').select('role,active,warehouse_deleted_at').eq('user_id',id).maybeSingle();if(targetError||!target||target.warehouse_deleted_at||!['user','warehouse_manager','admin'].includes(target.role))return reply({error:'Bu kullanıcı yönetilemez.'});
if(b.action==='rename'){const username=String(b.username||'').trim().toLowerCase();if(!/^[a-z0-9._-]{3,64}$/.test(username))return reply({error:'Kullanıcı adı 3–64 karakter olmalı.'});const {data:exists,error:look}=await db.from('studio_members').select('user_id').ilike('username',username.replace(/([_%\\])/g,'\\$1')).neq('user_id',id).is('warehouse_deleted_at',null).limit(1);if(look)throw look;if(exists?.length)return reply({error:'Bu kullanıcı adı zaten kullanımda.'});const {error}=await db.from('studio_members').update({username}).eq('user_id',id).is('warehouse_deleted_at',null);if(error)return reply({error:error.message});return reply({ok:true})}
if(b.action==='setPermissions'){let permissions=parsePermissions(b.permissions);const {error}=await db.from('studio_members').update({warehouse_permissions:permissions}).eq('user_id',id).in('role',['user','warehouse_manager','admin']);if(error)return reply({error:error.message});return reply({ok:true})}
if(b.action==='resetPassword'){let password=String(b.password||'');if(password.length<12||password.length>128||target.warehouse_deleted_at)return reply({error:'Aktif kullanıcı için 12–128 karakterli şifre girin.'});const {error}=await db.auth.admin.updateUserById(id,{password});if(error)return reply({error:error.message});return reply({ok:true})}
let patch:Record<string,unknown>;if(b.action==='delete')patch={active:false,warehouse_deleted_at:new Date().toISOString(),username:null};else if(b.action==='enable'){if(target.warehouse_deleted_at)return reply({error:'Önce silinen hesabı geri yükleyin.'});patch={active:true}}else patch={active:false};
const {error}=await db.from('studio_members').update(patch).eq('user_id',id).in('role',['user','warehouse_manager','admin']);if(error)return reply({error:error.message});return reply({ok:true});
}catch(e){console.error('warehouse member operation failed');return reply({error:'Kullanıcı işlemi tamamlanamadı.'},500)}
});