"""Single replica persistent worker. Run separately from the web API."""
import time, logging
from datetime import datetime
from zoneinfo import ZoneInfo
from psycopg.types.json import Jsonb
from storage import connect, object_path, finish_document, fail_document
from ocr_engine import recognize
from mail_ingest import scan_account,sync_accounts

LOG=logging.getLogger('invoice-worker')
ZONE=ZoneInfo('Europe/Amsterdam')

def schedule_due(now=None):
    now=now or datetime.now(ZONE)
    with connect() as conn,conn.cursor() as cur:
        cur.execute("""SELECT s.id,s.account_id FROM scan_schedules s JOIN mail_accounts a ON a.id=s.account_id
          WHERE s.enabled AND a.enabled AND s.timezone='Europe/Amsterdam' AND s.local_time<=%s
          AND (s.last_enqueued_date IS NULL OR s.last_enqueued_date<%s) FOR UPDATE OF s""",(now.time(),now.date()))
        for row in cur.fetchall():
            # If a manual scan is already pending/running, it covers this due scan.
            cur.execute("""INSERT INTO scan_jobs(account_id,trigger_type) VALUES(%s,'scheduled')
              ON CONFLICT(account_id) WHERE status IN ('pending','running') DO NOTHING""",(row['account_id'],))
            cur.execute('UPDATE scan_schedules SET last_enqueued_date=%s WHERE id=%s',(now.date(),row['id']))

def claim_scan():
    with connect() as conn,conn.cursor() as cur:
        cur.execute("""UPDATE scan_jobs SET status='running',started_at=now() WHERE id=(SELECT j.id FROM scan_jobs j
          JOIN mail_accounts a ON a.id=j.account_id WHERE j.status='pending' AND a.enabled ORDER BY j.id LIMIT 1 FOR UPDATE OF j SKIP LOCKED)
          RETURNING id,account_id""")
        job=cur.fetchone()
        if not job:return None
        cur.execute('SELECT * FROM mail_accounts WHERE id=%s',(job['account_id'],));return job,cur.fetchone()

def run_scan():
    claimed=claim_scan()
    if not claimed:return False
    job,account=claimed
    try:
        result=scan_account(account)
        with connect() as conn,conn.cursor() as cur:
            cur.execute("UPDATE scan_jobs SET status='done',finished_at=now(),result=%s WHERE id=%s",(Jsonb(result),job['id']))
            if result['more']:
                cur.execute("""INSERT INTO scan_jobs(account_id,trigger_type) VALUES(%s,'scheduled')
                  ON CONFLICT(account_id) WHERE status IN ('pending','running') DO NOTHING""",(job['account_id'],))
    except Exception as exc:
        LOG.error('Mail scan %s failed: %s',job['id'],type(exc).__name__)
        with connect() as conn,conn.cursor() as cur:
            cur.execute("UPDATE scan_jobs SET status='failed',finished_at=now(),error_message=%s WHERE id=%s",('Mail scan failed: '+type(exc).__name__,job['id']))
    return True

def run_ocr():
    with connect() as conn,conn.cursor() as cur:
        cur.execute("""UPDATE invoice_documents SET status='processing',started_at=now(),attempts=attempts+1
          WHERE id=(SELECT id FROM invoice_documents WHERE status='pending' AND storage_key IS NOT NULL ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED)
          RETURNING id,storage_key""");doc=cur.fetchone()
    if not doc:return False
    try:
        pages=recognize(object_path(doc['storage_key']))
        finish_document(doc['id'],pages)
    except Exception as exc:
        LOG.error('OCR document %s failed: %s',doc['id'],type(exc).__name__)
        fail_document(doc['id'],'OCR failed: '+type(exc).__name__)
    return True

def run():
    logging.basicConfig(level=logging.INFO)
    # One worker replica only. A DB advisory lock prevents accidental duplicate workers.
    while True:
        try:
            with connect() as leader:
                leader.autocommit=True
                if not leader.execute('SELECT pg_try_advisory_lock(751006) AS acquired').fetchone()['acquired']:
                    time.sleep(15);continue
                # Recover any jobs interrupted by a previous process restart; no fabricated success.
                leader.execute("UPDATE invoice_documents SET status='failed',error_message='Worker interrupted; retry manually' WHERE status='processing'")
                leader.execute("UPDATE scan_jobs SET status='pending',started_at=NULL WHERE status='running'")
                sync_accounts()
                while True:
                    leader.execute('SELECT 1')
                    schedule_due()
                    did_mail=run_scan()
                    did_ocr=run_ocr()
                    if not did_mail and not did_ocr:time.sleep(30)
        except Exception as exc:
            LOG.error('Worker unavailable: %s',type(exc).__name__);time.sleep(30)

if __name__=='__main__':run()
