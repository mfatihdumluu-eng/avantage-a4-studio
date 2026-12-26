"""Portable private original storage and PostgreSQL metadata. Never expose a filesystem path."""
import os, re, hashlib, tempfile
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from ocr_engine import extract_text, MODEL

MAX_BYTES=20*1024*1024
TYPES={'.pdf':'application/pdf','.png':'image/png','.jpg':'image/jpeg'}

def connect():
    return psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10,row_factory=dict_row)

def identify(data):
    if len(data)>MAX_BYTES: raise ValueError('En fazla 20 MB')
    if data.startswith(b'%PDF-'): return '.pdf'
    if data.startswith(b'\x89PNG\r\n\x1a\n'): return '.png'
    if data.startswith(b'\xff\xd8\xff'): return '.jpg'
    raise ValueError('PDF, PNG veya JPEG gerekli')

def object_path(key):
    if not key or not re.fullmatch(r'[0-9a-f]{64}\.(pdf|png|jpg)',key): raise ValueError('Invalid object key')
    root=Path(os.environ.get('DOCUMENT_DIR','/data/documents')).resolve()
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    return root/key

def enqueue_document(data,filename,source='upload'):
    suffix=identify(data); digest=hashlib.sha256(data).hexdigest(); key=digest+suffix
    target=object_path(key)
    if not target.exists():
        fd,tmp=tempfile.mkstemp(dir=target.parent)
        try:
            with os.fdopen(fd,'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,target)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    filename=Path((filename or 'fatura').replace('\\','/')).name[:240].replace('\x00','') or 'fatura'
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO invoice_documents(sha256,filename,status,storage_key,content_type,source)
                   VALUES (%s,%s,'pending',%s,%s,%s) ON CONFLICT(sha256) DO NOTHING RETURNING id,status""",
                   (digest,filename,key,TYPES[suffix],source))
        row=cur.fetchone()
        if row: return {**row,'duplicate':False}
        cur.execute('SELECT id,status FROM invoice_documents WHERE sha256=%s',(digest,))
        return {**cur.fetchone(),'duplicate':True}

def get_document(document_id):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT d.id,d.filename,d.status,d.source,d.created_at,d.error_message,
          d.content_type,d.storage_key,d.raw_ocr,a.raw_text,a.verified_text,
          m.invoice_number,m.invoice_date,m.branch_code,m.document_kind,m.supplier_id,m.related_document_id,
          m.subtotal,m.vat_total,m.grand_total,m.currency,s.name AS supplier_name
          FROM invoice_documents d LEFT JOIN invoice_text_archive a ON a.document_id=d.id
          LEFT JOIN invoice_metadata m ON m.document_id=d.id LEFT JOIN suppliers s ON s.id=m.supplier_id WHERE d.id=%s""",(document_id,))
        row=cur.fetchone()
        if not row:return None
        cur.execute('SELECT * FROM invoice_lines WHERE document_id=%s ORDER BY line_no',(document_id,)); row['lines']=cur.fetchall()
        cur.execute('SELECT * FROM invoice_extra_info WHERE document_id=%s ORDER BY id',(document_id,)); row['extra_info']=cur.fetchall()
        return row

def list_documents(limit=100):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT d.id,d.filename,d.status,d.source,d.created_at,d.error_message,m.invoice_number,
          m.invoice_date,m.branch_code,s.name AS supplier_name FROM invoice_documents d
          LEFT JOIN invoice_metadata m ON m.document_id=d.id LEFT JOIN suppliers s ON s.id=m.supplier_id
          ORDER BY d.id DESC LIMIT %s""",(min(500,max(1,limit)),)); return cur.fetchall()

def finish_document(document_id,pages):
    raw=extract_text(pages)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE invoice_documents SET raw_ocr=%s,status='needs_review',completed_at=now(),error_message=NULL
                       WHERE id=%s AND status='processing'""",(Jsonb(pages),document_id))
        if cur.rowcount!=1: raise RuntimeError('Unexpected processing state')
        cur.execute("""INSERT INTO invoice_text_archive(document_id,raw_text,extraction_version)
          VALUES (%s,%s,%s) ON CONFLICT(document_id) DO NOTHING""",(document_id,raw,MODEL))

def fail_document(document_id,message='OCR failed; manual retry needed'):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE invoice_documents SET status='failed',error_message=%s,completed_at=now() WHERE id=%s AND status='processing'",(message,document_id))

def retry_document(document_id):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE invoice_documents SET status='pending',error_message=NULL WHERE id=%s AND status='failed' AND storage_key IS NOT NULL RETURNING id",(document_id,))
        return bool(cur.fetchone())
