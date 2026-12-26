"""Read-only TLS IMAP ingestion: configured mailbox/folder only; no read flags or deletions."""
import os, json, ssl, imaplib, re
from email import policy
from email.parser import BytesParser
from datetime import date
from storage import connect, enqueue_document, identify, MAX_BYTES

MAX_MESSAGE=30*1024*1024

def mail_configs():
    cfg=json.loads(os.environ.get('MAIL_ACCOUNTS_JSON','[]'))
    if not isinstance(cfg,list): raise ValueError('MAIL_ACCOUNTS_JSON must be a list')
    return {entry['email']:entry for entry in cfg}

def sync_accounts():
    with connect() as conn, conn.cursor() as cur:
        for email,entry in mail_configs().items():
            if not entry.get('host') or not entry.get('password') or not entry.get('folder') or not entry.get('since'):
                raise ValueError('Each mailbox requires host, password, folder and since')
            date.fromisoformat(entry['since'])
            cur.execute("""INSERT INTO mail_accounts(email,provider,secret_reference,enabled) VALUES(%s,'imap',%s,true)
              ON CONFLICT(email) DO UPDATE SET secret_reference=EXCLUDED.secret_reference""",(email,email))

def scan_account(account):
    cfg=mail_configs().get(account['email'])
    if not cfg or not account['enabled']: raise ValueError('Mailbox disabled or not configured')
    counts={'messages':0,'queued':0,'duplicates':0,'skipped':0,'more':False}
    # Use explicit folder and initial date (e.g. invoices folder), so an entire mailbox is not copied by accident.
    since=date.fromisoformat(cfg['since']).strftime('%d-%b-%Y')
    with imaplib.IMAP4_SSL(cfg['host'],int(cfg.get('port',993)),ssl_context=ssl.create_default_context(),timeout=30) as box:
        box.login(cfg.get('username',account['email']),cfg['password'])
        folder='"'+cfg['folder'].replace('\\','\\\\').replace('"','\\"')+'"'
        status,_=box.select(folder,readonly=True)
        if status!='OK':raise RuntimeError('Mailbox folder unavailable')
        _,valid=box.response('UIDVALIDITY')
        validity=valid[0].decode() if valid and valid[0] else None
        if not validity:raise RuntimeError('Missing UIDVALIDITY')
        last=account['last_uid'] if account['uid_validity']==validity else 0
        status,data=box.uid('SEARCH',None,'UID',f'{last+1}:*','SINCE',since)
        if status!='OK':raise RuntimeError('Mailbox search failed')
        uids=sorted(set(int(x) for x in data[0].split() if int(x)>last))
        counts['more']=len(uids)>100
        for uid in uids[:100]:
            status,parts=box.uid('FETCH',str(uid),'(RFC822.SIZE)')
            if status!='OK' or not parts or not isinstance(parts[0],bytes):raise RuntimeError('Message size unavailable')
            size=re.search(rb'RFC822.SIZE (\d+)',parts[0])
            if not size:raise RuntimeError('Message size unavailable')
            if int(size.group(1))>MAX_MESSAGE:
                counts['skipped']+=1
            else:
                status,parts=box.uid('FETCH',str(uid),'(BODY.PEEK[])')
                raw=next((x[1] for x in parts if isinstance(x,tuple)),None)
                if status!='OK' or raw is None:raise RuntimeError('Message download failed')
                msg=BytesParser(policy=policy.default).parsebytes(raw)
                counts['messages']+=1
                for i,part in enumerate(msg.iter_attachments()):
                    if part.is_multipart():continue
                    data=part.get_payload(decode=True) or b''
                    try: identify(data)
                    except ValueError:counts['skipped']+=1;continue
                    result=enqueue_document(data,part.get_filename() or 'mail-attachment',source='mail')
                    with connect() as conn,conn.cursor() as cur:
                        cur.execute("""INSERT INTO mail_attachments(account_id,message_id,attachment_id,document_id)
                            VALUES(%s,%s,%s,%s) ON CONFLICT(account_id,message_id,attachment_id) DO NOTHING""",
                            (account['id'],f'{validity}:{uid}',str(i),result['id']))
                    counts['duplicates' if result['duplicate'] else 'queued']+=1
            # Only advance after all eligible attachments have been persisted.
            with connect() as conn,conn.cursor() as cur:
                cur.execute('UPDATE mail_accounts SET uid_validity=%s,last_uid=%s WHERE id=%s',(validity,uid,account['id']))
    return counts
