"""Explicit human confirmation. No OCR field becomes a price observation until reviewed."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Literal
from pydantic import BaseModel, Field
from storage import connect

BRANCHES=['Wielwijk','Rivierenplein','Breda','Bergen op Zoom','Utrecht','Tilburg','Eindhoven','Gorinchem','Schiedam']
D=Decimal
class Line(BaseModel):
    product_id: Optional[int]=None
    product_code: Optional[str]=None
    description: str=Field(min_length=1,max_length=500)
    quantity: D
    unit_price: D
    units_per_invoice_unit: Optional[D]=Field(default=None,gt=0)
    vat_rate: Optional[D]=Field(default=None,ge=0,le=100)
    line_total: D
    source_page: Optional[int]=Field(default=None,ge=1)
class Extra(BaseModel):
    kind: str=Field(min_length=1,max_length=80)
    description: Optional[str]=None
    amount: Optional[D]=None
    percentage: Optional[D]=None
    line_no: Optional[int]=Field(default=None,ge=1)
    related_document_id: Optional[int]=None
    source_page: Optional[int]=Field(default=None,ge=1)
class Review(BaseModel):
    supplier_id: int
    branch_code: str
    invoice_number: str=Field(min_length=1,max_length=100)
    invoice_date: date
    document_kind: Literal['invoice','credit','return']='invoice'
    related_document_id: Optional[int]=None
    currency: str=Field(default='EUR',pattern=r'^[A-Z]{3}$')
    subtotal: D
    vat_total: D
    grand_total: D
    # Invoice-wide discounts/charges enter here ONLY to reconcile printed totals.
    # They never change the quoted original price comparisons.
    invoice_adjustment: D=D('0')
    lines: list[Line]=Field(min_length=1,max_length=2000)
    extras: list[Extra]=Field(default_factory=list,max_length=2000)
    verified_text: Optional[str]=None
    confirmed_original: bool=False

def cents(x):return x.quantize(D('0.01'),rounding=ROUND_HALF_UP)

def validate(r):
    errors=[]
    if r.branch_code not in BRANCHES:errors.append('Şube geçerli değil')
    if not r.confirmed_original:errors.append('Orijinal faturadan kontrol onayı gerekli')
    if abs(cents(r.subtotal+r.vat_total-r.grand_total))>D('0.02'):errors.append('Ara toplam + BTW genel toplamla uyuşmuyor')
    if abs(cents(sum((x.line_total for x in r.lines),D('0'))+r.invoice_adjustment-r.subtotal))>D('0.02'):errors.append('Satır toplamları ve fatura düzeltmesi ara toplamla uyuşmuyor')
    for i,x in enumerate(r.lines,1):
        if r.document_kind=='invoice' and (x.quantity<=0 or x.unit_price<0):errors.append(f'Satır {i}: geçersiz miktar veya fiyat')
        adjustments=sum((e.amount or D('0') for e in r.extras if e.line_no==i and e.kind in ('discount','charge')),D('0'))
        if abs(cents(x.quantity*x.unit_price+adjustments-x.line_total))>D('0.02'):
            errors.append(f'Satır {i}: miktar × fiyat + belgelenen satır düzeltmeleri uyuşmuyor')
        if x.product_id and x.units_per_invoice_unit is None:errors.append(f'Satır {i}: birim dönüşümü onaylanmalı')
    if any(e.line_no and e.line_no>len(r.lines) for e in r.extras):errors.append('Ek bilginin satır numarası geçersiz')
    if r.invoice_adjustment!=sum((e.amount or D('0') for e in r.extras if e.line_no is None and e.kind in ('discount','charge')),D('0')):errors.append('Genel fatura düzeltmesi ek bilgilerdeki indirim/masrafla uyuşmuyor')
    return errors

def approve(document_id,r):
    errors=validate(r)
    if errors:raise ValueError('; '.join(errors))
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM invoice_documents WHERE id=%s AND status='needs_review' FOR UPDATE",(document_id,))
        if not cur.fetchone():raise ValueError('Yalnızca kontrol bekleyen belge onaylanabilir')
        cur.execute('SELECT id FROM suppliers WHERE id=%s',(r.supplier_id,))
        if not cur.fetchone():raise ValueError('Tedarikçi bulunamadı')
        # Supplier/number/branch collision must be inspected; not a silent second purchase.
        cur.execute('SELECT document_id FROM invoice_metadata WHERE supplier_id=%s AND invoice_number=%s AND branch_code=%s AND document_kind=%s AND document_id<>%s',(r.supplier_id,r.invoice_number,r.branch_code,r.document_kind,document_id))
        if cur.fetchone():raise ValueError('Aynı tedarikçi, şube ve fatura numaralı belge zaten kayıtlı')
        cur.execute("""INSERT INTO invoice_metadata(document_id,supplier_id,branch_code,invoice_number,invoice_date,document_kind,related_document_id,currency,subtotal,vat_total,grand_total)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",(document_id,r.supplier_id,r.branch_code,r.invoice_number,r.invoice_date,r.document_kind,r.related_document_id,r.currency,r.subtotal,r.vat_total,r.grand_total))
        ids={}
        for i,x in enumerate(r.lines,1):
            normalized=x.quantity*x.units_per_invoice_unit if x.units_per_invoice_unit else None
            cur.execute("""INSERT INTO invoice_lines(document_id,line_no,product_code,description,quantity,unit_price,vat_rate,line_total,normalized_quantity,units_per_invoice_unit,source_page)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",(document_id,i,x.product_code,x.description,x.quantity,x.unit_price,x.vat_rate,x.line_total,normalized,x.units_per_invoice_unit,x.source_page))
            line_id=cur.fetchone()['id'];ids[i]=line_id
            if x.product_id and r.document_kind=='invoice':
                cur.execute("""INSERT INTO product_price_observations(invoice_line_id,product_id,supplier_id,branch_code,invoice_date,currency,net_unit_price,vat_rate)
                  VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",(line_id,x.product_id,r.supplier_id,r.branch_code,r.invoice_date,r.currency,x.unit_price/x.units_per_invoice_unit,x.vat_rate))
        for e in r.extras:
            cur.execute('INSERT INTO invoice_extra_info(document_id,line_id,kind,description,amount,percentage,related_document_id,source_page) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',(document_id,ids.get(e.line_no),e.kind,e.description,e.amount,e.percentage,e.related_document_id,e.source_page))
        if r.verified_text is not None:
            cur.execute('SELECT coalesce(verified_text,raw_text) AS previous FROM invoice_text_archive WHERE document_id=%s',(document_id,));old=cur.fetchone()
            if old and old['previous']!=r.verified_text:
                cur.execute("INSERT INTO invoice_text_revisions(document_id,previous_text,revised_text,editor_id,reason) VALUES(%s,%s,%s,'test-admin','Manual review')",(document_id,old['previous'],r.verified_text))
                cur.execute('UPDATE invoice_text_archive SET verified_text=%s WHERE document_id=%s',(r.verified_text,document_id))
        cur.execute("UPDATE invoice_documents SET status='approved' WHERE id=%s",(document_id,))
