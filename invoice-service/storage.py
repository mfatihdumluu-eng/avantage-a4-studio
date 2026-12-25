"""PostgreSQL persistence for OCR documents. Credentials are environment-only."""
import os
import hashlib
import psycopg
from psycopg.types.json import Jsonb

def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10)

def reserve_document(data: bytes, filename: str):
    digest = hashlib.sha256(data).hexdigest()
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""INSERT INTO invoice_documents (sha256,filename,status)
            VALUES (%s,%s,'processing') ON CONFLICT (sha256) DO NOTHING
            RETURNING id""", (digest,filename))
        row=cur.fetchone()
        if row:
            return row[0], True
        cur.execute("SELECT id FROM invoice_documents WHERE sha256=%s",(digest,))
        return cur.fetchone()[0], False

def finish_document(document_id, pages):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE invoice_documents SET raw_ocr=%s,status='needs_review'
            WHERE id=%s AND status='processing'""",(Jsonb(pages),document_id))
        if cur.rowcount != 1:
            raise RuntimeError("Document state changed")

def fail_document(document_id):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE invoice_documents SET status='failed' WHERE id=%s AND status='processing'",(document_id,))
