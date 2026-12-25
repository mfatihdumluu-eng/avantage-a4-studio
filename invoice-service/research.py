from storage import connect
from psycopg.rows import dict_row

def research(supplier_id, product_ids, date_from, date_to, branches=None):
    if date_from > date_to or not product_ids:
        raise ValueError("Invalid date range or empty product selection")
    query = """
    WITH selected AS (
      SELECT * FROM approved_invoice_price_search
      WHERE supplier_id=%s AND product_id=ANY(%s)
        AND invoice_date BETWEEN %s AND %s
        AND (%s::text[] IS NULL OR branch_code=ANY(%s::text[]))
        AND branch_code IS NOT NULL
    ), priced AS (
      SELECT *, min(net_unit_price) OVER
        (PARTITION BY product_id,currency) AS reference_price
      FROM selected
    )
    SELECT p.*, net_unit_price-reference_price AS unit_difference,
      (net_unit_price-reference_price)*quantity AS total_difference,
      CASE WHEN reference_price>0 THEN
        100*(net_unit_price-reference_price)/reference_price END AS difference_percent,
      COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'kind',e.kind,'description',e.description,'amount',e.amount,
        'percentage',e.percentage,'related_document_id',e.related_document_id,
        'source_page',e.source_page,'scope',CASE WHEN e.line_id IS NULL
          THEN 'invoice' ELSE 'line' END))
        FROM invoice_extra_info e WHERE e.document_id=p.document_id
        AND (e.line_id IS NULL OR e.line_id=p.line_id)), '[]'::jsonb) AS extra_info
    FROM priced p ORDER BY unit_difference DESC,invoice_date,document_id
    """
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query,(supplier_id,product_ids,date_from,date_to,branches,branches))
        rows=cur.fetchall()
    return {"differences":[r for r in rows if r["unit_difference"]>0],
            "reference_records":[r for r in rows if r["unit_difference"]==0]}
