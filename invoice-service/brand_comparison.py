from storage import connect
from psycopg.rows import dict_row

def candidates(product_id):
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
        SELECT c.id,c.name,c.brand,c.ean,c.package_quantity,c.unit,
        CASE WHEN lower(trim(c.name))=lower(trim(p.name))
          THEN 'same_name' ELSE 'similar_name' END AS match_type
        FROM product_catalog p JOIN product_catalog c ON c.id<>p.id
        WHERE p.id=%s AND (
          lower(trim(c.name))=lower(trim(p.name)) OR
          to_tsvector('simple',c.name) @@ plainto_tsquery('simple',p.name))
        ORDER BY match_type='same_name' DESC,c.name LIMIT 100
        """,(product_id,))
        return cur.fetchall()

from research import classify, SELECT_COLUMNS

def compare_family(family_id,date_from,date_to):
    if date_from>date_to:
        raise ValueError("Invalid date range")
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(f"""
        SELECT {SELECT_COLUMNS}, f.base_unit
        FROM approved_invoice_price_search p
        JOIN product_comparison_members m ON m.product_id=p.product_id
        JOIN product_comparison_families f ON f.id=m.family_id
        LEFT JOIN invoice_price_basis b ON b.observation_id=p.observation_id
        WHERE f.id=%s AND m.review_status='accepted'
          AND p.invoice_date BETWEEN %s AND %s
        ORDER BY p.invoice_date DESC
        """,(family_id,date_from,date_to))
        return classify(cur.fetchall(), family=True)
