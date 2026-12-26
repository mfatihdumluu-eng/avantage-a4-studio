"""Name similarity gives candidates only; distinct brands remain distinct products."""
import re,unicodedata
from difflib import SequenceMatcher
from storage import connect

def tokens(value):
    value=unicodedata.normalize('NFKD',value or '').casefold()
    return {x for x in re.findall(r'[^\W_]+',value) if any(c.isalpha() for c in x) and len(x)>1}

def candidate_score(left,right):
    a=tokens(left['name'])-tokens(left.get('brand'));b=tokens(right['name'])-tokens(right.get('brand'))
    if not a or not b:return 0
    if a==b:return 1
    overlap=len(a&b)/len(a|b)
    ratio=SequenceMatcher(None,' '.join(sorted(a)),' '.join(sorted(b))).ratio()
    return max(overlap,ratio if ratio>=.75 else 0)

def candidates(product_id):
    with connect() as conn,conn.cursor() as cur:
        cur.execute('SELECT id,name,brand,ean,package_quantity,unit FROM product_catalog WHERE id=%s',(product_id,));p=cur.fetchone()
        if not p:raise ValueError('Ürün bulunamadı')
        # Shared term or exact name; restrict candidate pool instead of scanning all full documents.
        keys=sorted(tokens(p['name'])-tokens(p.get('brand')))[:20]
        if not keys:return []
        cur.execute("""SELECT id,name,brand,ean,package_quantity,unit FROM product_catalog WHERE id<>%s
          AND (lower(name)=lower(%s) OR to_tsvector('simple',name) @@ to_tsquery('simple',%s)) ORDER BY name,id LIMIT 1000""",
          (product_id,p['name'],' | '.join(keys)))
        scored=[]
        for c in cur.fetchall():
            score=candidate_score(p,c)
            if score<.35:continue
            c['match_type']='same_name' if score==1 else 'similar_name';c['different_brand']=bool(p.get('brand') and c.get('brand') and p['brand'].casefold()!=c['brand'].casefold());c['score']=round(score,3);scored.append(c)
        return sorted(scored,key=lambda c:(-c['score'],c['name']))[:100]

def compare_family(family_id,date_from,date_to):
    if date_from>date_to:raise ValueError('Invalid date range')
    with connect() as conn,conn.cursor() as cur:
        cur.execute("""SELECT p.*,f.base_unit,m.base_quantity,p.net_unit_price/m.base_quantity AS normalized_price,l.source_page
          FROM approved_invoice_price_search p JOIN invoice_lines l ON l.id=p.line_id
          JOIN product_comparison_members m ON m.product_id=p.product_id JOIN product_comparison_families f ON f.id=m.family_id
          WHERE f.id=%s AND m.review_status='accepted' AND p.invoice_date BETWEEN %s AND %s
            AND l.normalized_quantity>0 AND l.units_per_invoice_unit>0 AND p.net_unit_price>0
          ORDER BY p.currency,normalized_price,p.invoice_date DESC LIMIT 10000""",(family_id,date_from,date_to));return cur.fetchall()
