from storage import connect
from ocr_engine import extract_text

def search_text(term,limit=100):
    term=term.strip()
    if not term: raise ValueError('Search term required')
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT a.document_id,d.filename,m.invoice_number,m.invoice_date,m.branch_code,
          s.name AS supplier_name,ts_headline('simple',coalesce(a.verified_text,a.raw_text),plainto_tsquery('simple',%s), 'StartSel=[[, StopSel=]], MaxFragments=2') AS excerpt
          FROM invoice_text_archive a JOIN invoice_documents d ON d.id=a.document_id
          LEFT JOIN invoice_metadata m ON m.document_id=d.id LEFT JOIN suppliers s ON s.id=m.supplier_id
          WHERE a.search_vector @@ plainto_tsquery('simple',%s) AND to_tsvector('simple',coalesce(a.verified_text,a.raw_text)) @@ plainto_tsquery('simple',%s)
          ORDER BY m.invoice_date DESC NULLS LAST,a.document_id DESC LIMIT %s""",(term,term,term,max(1,min(limit,500))))
        return cur.fetchall()
