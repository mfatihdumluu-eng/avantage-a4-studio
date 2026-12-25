from storage import connect
from psycopg.rows import dict_row

def extract_text(pages):
    blocks=[]
    def visit(node):
        if isinstance(node, dict):
            if isinstance(node.get("block_content"),str):
                blocks.append(node["block_content"])
            else:
                for value in node.values():
                    visit(value)
        elif isinstance(node,list):
            for value in node:
                visit(value)
    visit(pages)
    if not blocks:
        raise ValueError("No recognized text blocks; review OCR output format")
    return "\n".join(blocks)

def search_text(term, limit=100):
    if not term.strip():
        raise ValueError("Search term required")
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""SELECT a.document_id,d.filename,m.invoice_number,
            m.invoice_date,m.branch_code,m.supplier_id,
            ts_headline('simple',coalesce(a.verified_text,a.raw_text),
                plainto_tsquery('simple',%s)) AS excerpt
            FROM invoice_text_archive a JOIN invoice_documents d ON d.id=a.document_id
            LEFT JOIN invoice_metadata m ON m.document_id=d.id
            WHERE a.search_vector @@ plainto_tsquery('simple',%s)
            ORDER BY m.invoice_date DESC NULLS LAST,a.document_id DESC LIMIT %s
        """,(term,term,max(1,min(limit,500))))
        return cur.fetchall()
