from storage import connect
from psycopg.rows import dict_row
from price_normalization import Line, normalize
from decimal import Decimal

def classify(rows, family=False):
    groups, review, excluded = {}, [], []
    for row in rows:
        row = dict(row)
        if row.get("free_sample") or row["net_unit_price"] <= 0:
            excluded.append(dict(row, reason="sample_or_nonpositive_price"))
            continue
        if not row.get("billing_unit"):
            review.append(dict(row, reason="unverified_billing_unit"))
            continue
        line = Line(row["quantity"], row["net_unit_price"], row["billing_unit"],
                    row.get("pack_size"), currency=row["currency"])
        result = normalize(line)
        if not result:
            review.append(dict(row, reason="invalid_unit_or_package"))
            continue
        unit, price = result
        if family and {"piece":"adet"}.get(row["base_unit"], row["base_unit"]) != unit:
            review.append(dict(row, reason="family_unit_mismatch"))
            continue
        factor = row["net_unit_price"] / price
        row.update(normalized_unit=unit, normalized_price=price,
                   normalized_quantity=row["quantity"] * factor)
        key = (row["currency"], unit) if family else (row["product_id"], row["currency"], unit)
        groups.setdefault(key, []).append(row)
    differences, references = [], []
    for group in groups.values():
        reference = min(r["normalized_price"] for r in group)
        for row in group:
            delta = row["normalized_price"] - reference
            row.update(reference_price=reference, unit_difference=delta,
                       total_difference=delta * row["normalized_quantity"],
                       difference_percent=Decimal(100) * delta / reference,
                       comparable_records=len(group))
            (differences if delta >= Decimal(".0001") else references).append(row)
    differences.sort(key=lambda r:r["difference_percent"], reverse=True)
    return {"differences":differences, "reference_records":references,
            "review_required":review, "excluded":excluded}

SELECT_COLUMNS = """p.*, b.unit AS billing_unit,b.pack_size,b.free_sample,
      COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'kind',e.kind,'description',e.description,'amount',e.amount,
        'percentage',e.percentage,'related_document_id',e.related_document_id,
        'source_page',e.source_page,'scope',CASE WHEN e.line_id IS NULL
          THEN 'invoice' ELSE 'line' END))
        FROM invoice_extra_info e WHERE e.document_id=p.document_id
        AND (e.line_id IS NULL OR e.line_id=p.line_id)), '[]'::jsonb) AS extra_info"""

def research(supplier_id, product_ids, date_from, date_to, branches=None):
    if date_from > date_to or not product_ids:
        raise ValueError("Invalid date range or empty product selection")
    query = f"""SELECT {SELECT_COLUMNS}
      FROM approved_invoice_price_search p
      LEFT JOIN invoice_price_basis b ON b.observation_id=p.observation_id
      WHERE p.supplier_id=%s AND p.product_id=ANY(%s)
        AND p.invoice_date BETWEEN %s AND %s
        AND (%s::text[] IS NULL OR p.branch_code=ANY(%s::text[]))
        AND p.branch_code IS NOT NULL
      ORDER BY p.invoice_date,p.document_id"""
    with connect() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query,(supplier_id,product_ids,date_from,date_to,branches,branches))
        return classify(cur.fetchall())
