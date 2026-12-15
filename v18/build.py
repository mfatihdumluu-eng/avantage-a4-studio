import json,os
"""Build isolated pages under ./preview, from the pinned test branch."""
from pathlib import Path
import re
root=Path(__file__).resolve().parent
out=root.parent/'preview'
out.mkdir(exist_ok=True)
def patch(old,new):
    global s
    if old not in s: raise ValueError('Source drift: '+old[:45])
    s=s.replace(old,new)

for file in ['merkez.html','studio-v17.html','depo-siparis.html']:
    s=(root.parent/file).read_text()
    patch('sskqgdvifsvzcaugbygy','avantage-v18-test')
    patch('https://avantage-v18-test.supabase.co','http://127.0.0.1:54321')
    patch(re.search(r'sb_publishable_[\w-]+',s)[0],json.dumps(os.getenv('LOCAL_ANON_KEY','local-test-key'))[1:-1].replace(chr(39),'').replace('<',''))
    patch('avantage-remember','avantage-v18-remember')
    if file!='depo-siparis.html': patch('studio-v17.html','studio-v18.html')
    if '<head>' not in s: patch('<html lang="tr">','<html lang="tr"><head>')
    patch('<head>',"""<head><meta http-equiv="Content-Security-Policy" content="connect-src 'self' http://127.0.0.1:54321; frame-src 'self'">"""+'<script>'+ (root/'access.js').read_text()+'</script>')
    if file=='merkez.html':
        patch('</body>',(root/'layout.html').read_text()+'</body>')
        patch('https://display-pilot-pilot.up.railway.app',"")
        patch('https://www.bsa-pos.com/tv/avantage/','/test-media/')
        patch('href="https://mfatihdumluu-eng.github.io/invoice-control/"','aria-disabled="true"');patch('Fatura kontrolünü aç →','Test bağlantısı yapılandırılmadı')
        patch('id="content" hidden>', 'id="content" hidden>'+(root/'panel.html').read_text())
        patch('brand();load().then', (root/'center.js').read_text()+'\nbrand();load().then')
        patch('showCenterRole(role){v18Clear();','showCenterRole(role){v18Clear();centerRole(role);')
        patch("if(event==='SIGNED_OUT'){","if(event==='SIGNED_OUT'){centerRole('');")
        patch('!m?.active||!roles[m.role]',"!allowed(m,'center')")
        patch('async function load(){',"async function load(){centerRole('');")
    if file=='depo-siparis.html':
        patch('!m?.active||!roles[m.role]',"!allowed(m,'order')")
    if file=='studio-v17.html':
        patch("if(!data?.active){studioUser=null","if(!allowed(data,'studio')){studioUser=null")
        patch('async function refreshMedia(){let box=', 'let mediaRevision=0;async function refreshMedia(){const revision=++mediaRevision;mediaPageIds=[];let box=')
        patch('await loadMediaFolders();let data=await bankQuery(q,status,96,activeMediaFolder,mediaOffset);',
              'await loadMediaFolders();if(revision!==mediaRevision)return;let data=await bankQuery(q,status,97,activeMediaFolder,mediaOffset);if(revision!==mediaRevision)return;const more=data.length>96;data=data.slice(0,96);')
        patch("disabled=data.length<96","disabled=!more")
        patch("syncMediaSelection()}catch(e){msg.textContent=e.message}}","syncMediaSelection()}catch(e){if(revision===mediaRevision)msg.textContent=e.message}}")
        patch(".order('created_at',{ascending:false}).range(offset,offset+limit-1)",".order('created_at',{ascending:false}).order('id').range(offset,offset+limit-1)")
        patch("let terms=bankTerms(raw);let query=", "let terms=bankTerms(raw);if(String(raw||'').trim()&&!terms.length)return [];let query=")
        patch("let {error}=await sb.from('studio_media').update({status}).eq('id',item.id);if(error)throw error;",
              "let {data:changed,error}=await sb.from('studio_media').update({status}).eq('id',item.id).eq('status',item.status).select('id');if(error||!changed?.length)throw error||Error('Görsel değişti veya yetki yok.');")
        patch("let {data,error}=await sb.rpc('studio_review_poster',{p_id:p.id,p_approve:approve});if(error||!data)throw Error(error?.message||'Afiş artık beklemede değil.');","await reviewPoster(sb,p.id,approve);")
    (out/file.replace('v17','v18')).write_text(s)
