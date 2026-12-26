from storage import connect

def research(supplier_id, product_ids, date_from, date_to, branches=None):
    if date_from>date_to or not product_ids:raise ValueError('Tarih aralığı veya ürün seçimi geçersiz')
    query="""WITH selected AS (
      SELECT p.*, l.normalized_quantity,l.unit_price AS printed_unit_price,l.units_per_invoice_unit,l.source_page
      FROM approved_invoice_price_search p JOIN invoice_lines l ON l.id=p.line_id
      WHERE p.supplier_id=%s AND p.product_id=ANY(%s) AND p.invoice_date BETWEEN %s AND %s
        AND (%s::text[] IS NULL OR p.branch_code=ANY(%s::text[])) AND p.branch_code IS NOT NULL
        AND l.normalized_quantity>0 AND l.units_per_invoice_unit>0 AND p.net_unit_price>0
    ), priced AS (SELECT *,min(net_unit_price) OVER(PARTITION BY product_id,currency) AS reference_price FROM selected)
    SELECT p.*,net_unit_price-reference_price AS unit_difference,
      round((net_unit_price-reference_price)*normalized_quantity,2) AS total_difference,
      100*(net_unit_price-reference_price)/reference_price AS difference_percent,
      COALESCE((SELECT jsonb_agg(jsonb_build_object('kind',e.kind,'description',e.description,'amount',e.amount,
        'percentage',e.percentage,'related_document_id',e.related_document_id,'source_page',e.source_page,
        'scope',CASE WHEN e.line_id IS NULL THEN 'invoice' ELSE 'line' END))
        FROM invoice_extra_info e WHERE e.document_id=p.document_id AND (e.line_id IS NULL OR e.line_id=p.line_id)), '[]'::jsonb) AS extra_info
    FROM priced p ORDER BY unit_difference DESC,invoice_date,document_id LIMIT 10000"""
    with connect() as conn,conn.cursor() as cur:
        cur.execute(query,(supplier_id,product_ids,date_from,date_to,branches,branches));rows=cur.fetchall()
    return {'differences':[r for r in rows if r['unit_difference']>0], 'reference_records':[r for r in rows if r['unit_difference']==0], 'limit':10000, 'possibly_truncated':len(rows)==10000}
