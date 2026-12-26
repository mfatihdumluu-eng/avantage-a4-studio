"""Independent Avantage invoice test API. All document/management routes require the test token."""
import os,secrets,logging
from pathlib import Path
from datetime import date,time
from decimal import Decimal
from typing import Optional
from fastapi import FastAPI, UploadFile, File, Header, HTTPException, Depends, Query
from fastapi.responses import FileResponse, PlainTextResponse, JSONResponse
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel,Field
from storage import connect,enqueue_document,get_document,list_documents,object_path,retry_document,MAX_BYTES
from text_archive import search_text
from research import research
from review import Review,approve,validate,BRANCHES
from brand_comparison import candidates,compare_family
from suggestions import propose
import psycopg

ROOT=Path(__file__).parent
app=FastAPI(title='Avantage Fatura Merkezi TEST',docs_url=None,redoc_url=None,openapi_url=None)

def auth(authorization:str=Header(default='')):
    token=os.environ.get('OCR_API_TOKEN','')
    if len(token)<24 or not secrets.compare_digest(authorization.encode(),('Bearer '+token).encode()):
        raise HTTPException(401,'Test yetkisi gerekli')

@app.middleware('http')
async def headers(request,call_next):
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Frame-Options']='DENY'
    return response

@app.exception_handler(ValueError)
async def value_error(request,exc):return JSONResponse(status_code=400,content={'detail':str(exc)})
@app.exception_handler(psycopg.Error)
async def db_error(request,exc):
    logging.getLogger('invoice-api').error('Database error: %s',type(exc).__name__)
    return JSONResponse(status_code=503,content={'detail':'Veritabanı işlemi tamamlanamadı'})

@app.get('/')
def index():return FileResponse(ROOT/'index.html')
@app.get('/ui.js')
def js():return FileResponse(ROOT/'ui.js',media_type='application/javascript')
@app.get('/ui.css')
def css():return FileResponse(ROOT/'ui.css',media_type='text/css')
@app.get('/health')
def health():return {'service':'invoice-test','model':'PaddleOCR-VL 1.6','status':'api_reachable'}

P=[Depends(auth)]
@app.get('/api/session',dependencies=P)
def session():
    with connect() as conn:conn.execute('SELECT 1')
    return {'ok':True,'branches':BRANCHES}
@app.post('/ocr',dependencies=P,status_code=202)
async def upload(file:UploadFile=File(...)):
    data=await file.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:raise HTTPException(413,'En fazla 20 MB')
    return await run_in_threadpool(enqueue_document,data,file.filename or 'invoice')
@app.get('/api/documents',dependencies=P)
def documents(limit:int=100):return list_documents(limit)
@app.get('/api/documents/{doc_id}',dependencies=P)
def document(doc_id:int):
    d=get_document(doc_id)
    if not d:raise HTTPException(404,'Fatura bulunamadı')
    d.pop('storage_key',None)
    d['suggested_lines']=propose(d.get('raw_ocr')) if d['status']=='needs_review' else []
    return d
@app.get('/api/documents/{doc_id}/original',dependencies=P)
def original(doc_id:int):
    d=get_document(doc_id)
    if not d or not d['storage_key']:raise HTTPException(404,'Orijinal belge bulunamadı')
    path=object_path(d['storage_key'])
    if not path.is_file():raise HTTPException(404,'Dosya depoda bulunamadı')
    # Attachment only: never render uploaded content as same-origin active content.
    return FileResponse(path,media_type=d['content_type'],filename=d['filename'])
@app.get('/api/documents/{doc_id}/text',dependencies=P)
def document_text(doc_id:int):
    d=get_document(doc_id)
    if not d or d['raw_text'] is None:raise HTTPException(404,'Metin bulunamadı')
    return PlainTextResponse(d['verified_text'] if d['verified_text'] is not None else d['raw_text'],headers={'Content-Disposition':f'attachment; filename="invoice-{doc_id}.txt"'})
@app.post('/api/documents/{doc_id}/retry',dependencies=P)
def retry(doc_id:int):
    if not retry_document(doc_id):raise HTTPException(409,'Belge tekrar işlenemez')
    return {'ok':True}
@app.post('/api/documents/{doc_id}/approve',dependencies=P)
def review(doc_id:int,body:Review):approve(doc_id,body);return {'ok':True}
@app.post('/api/validate',dependencies=P)
def check(body:Review):return {'errors':validate(body)}
@app.get('/api/search',dependencies=P)
def search(q:str=Query(min_length=1,max_length=250)):return search_text(q)

class Supplier(BaseModel):
    name:str=Field(min_length=1,max_length=200)
    vat_number:Optional[str]=None
    kvk_number:Optional[str]=None
    address:Optional[str]=None
    city:Optional[str]=None
    phone:Optional[str]=None
    email:Optional[str]=None
    website:Optional[str]=None
    payment_days:Optional[int]=Field(default=None,ge=0,le=365)
@app.get('/api/suppliers',dependencies=P)
def suppliers():
    with connect() as conn,conn.cursor() as cur:
        cur.execute('SELECT s.id,s.name,s.vat_number,p.kvk_number,p.address,p.city,p.phone,p.email,p.website,p.payment_days FROM suppliers s LEFT JOIN supplier_profiles p ON p.supplier_id=s.id ORDER BY s.name LIMIT 1000');return cur.fetchall()
@app.get('/api/suppliers/{supplier_id}',dependencies=P)
def supplier_detail(supplier_id:int):
    with connect() as conn,conn.cursor() as cur:
        cur.execute('SELECT s.id,s.name,s.vat_number,p.kvk_number,p.address,p.city,p.phone,p.email,p.website,p.payment_days FROM suppliers s LEFT JOIN supplier_profiles p ON p.supplier_id=s.id WHERE s.id=%s',(supplier_id,));row=cur.fetchone()
        if not row:raise HTTPException(404,'Firma bulunamadı')
        cur.execute('SELECT document_id,invoice_number,invoice_date,branch_code,document_kind,grand_total,currency FROM invoice_metadata WHERE supplier_id=%s ORDER BY invoice_date DESC LIMIT 200',(supplier_id,));row['invoices']=cur.fetchall();return row
@app.post('/api/suppliers',dependencies=P)
def new_supplier(body:Supplier):
    with connect() as conn,conn.cursor() as cur:
        cur.execute('INSERT INTO suppliers(name,vat_number) VALUES(%s,%s) RETURNING id',(body.name,body.vat_number or None));sid=cur.fetchone()['id']
        cur.execute('INSERT INTO supplier_profiles(supplier_id,kvk_number,address,city,phone,email,website,payment_days) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',(sid,body.kvk_number or None,body.address,body.city,body.phone,body.email,body.website,body.payment_days));return {'id':sid}
class Product(BaseModel):
    name:str=Field(min_length=1,max_length=200)
    brand:Optional[str]=None
    ean:Optional[str]=None
    package_quantity:Optional[Decimal]=Field(default=None,gt=0)
    unit:Optional[str]=None
@app.get('/api/products',dependencies=P)
def products(q:str=''):
    with connect() as conn,conn.cursor() as cur:
        cur.execute("SELECT id,name,brand,ean,package_quantity,unit FROM product_catalog WHERE %s='' OR concat_ws(' ',brand,name,ean) ILIKE %s ORDER BY name,id LIMIT 1000",(q,'%'+q+'%'));return cur.fetchall()
@app.post('/api/products',dependencies=P)
def new_product(body:Product):
    with connect() as conn,conn.cursor() as cur:
        cur.execute('INSERT INTO product_catalog(name,brand,ean,package_quantity,unit) VALUES(%s,%s,%s,%s,%s) RETURNING id',(body.name,body.brand,body.ean or None,body.package_quantity,body.unit));return cur.fetchone()
@app.get('/api/products/{product_id}/alternatives',dependencies=P)
def alternatives(product_id:int):return candidates(product_id)
@app.get('/api/families/{family_id}/comparison',dependencies=P)
def family(family_id:int,start:date,end:date):return compare_family(family_id,start,end)
class Group(BaseModel):
    name:str=Field(min_length=1,max_length=150)
    product_ids:list[int]=Field(default_factory=list,max_length=500)
    terms:list[str]=Field(default_factory=list,max_length=50)
@app.get('/api/groups',dependencies=P)
def groups():
    with connect() as conn,conn.cursor() as cur:
        cur.execute("""SELECT g.id,g.name,ARRAY(SELECT product_id FROM product_group_members WHERE group_id=g.id) AS product_ids,
          ARRAY(SELECT term FROM product_group_terms WHERE group_id=g.id) AS terms FROM product_groups g ORDER BY g.name""");return cur.fetchall()
@app.post('/api/groups',dependencies=P)
def new_group(body:Group):
    with connect() as conn,conn.cursor() as cur:
        cur.execute('INSERT INTO product_groups(name) VALUES(%s) RETURNING id',(body.name,));gid=cur.fetchone()['id']
        for pid in set(body.product_ids):cur.execute('INSERT INTO product_group_members VALUES(%s,%s)',(gid,pid))
        for term in {x.strip()[:250] for x in body.terms if x.strip()}:cur.execute('INSERT INTO product_group_terms VALUES(%s,%s)',(gid,term))
        return {'id':gid}
@app.get('/api/groups/{group_id}/documents',dependencies=P)
def group_documents(group_id:int):
    with connect() as conn,conn.cursor() as cur:
        cur.execute("""SELECT DISTINCT a.document_id,d.filename,m.invoice_number,m.invoice_date,m.branch_code,s.name AS supplier_name
          FROM invoice_text_archive a JOIN invoice_documents d ON d.id=a.document_id LEFT JOIN invoice_metadata m ON m.document_id=d.id LEFT JOIN suppliers s ON s.id=m.supplier_id
          WHERE EXISTS(SELECT 1 FROM product_group_terms t WHERE t.group_id=%s AND a.search_vector@@plainto_tsquery('simple',t.term))
            OR EXISTS(SELECT 1 FROM invoice_lines l JOIN product_price_observations p ON p.invoice_line_id=l.id JOIN product_group_members gm ON gm.product_id=p.product_id WHERE l.document_id=a.document_id AND gm.group_id=%s)
          ORDER BY m.invoice_date DESC NULLS LAST,a.document_id DESC LIMIT 500""",(group_id,group_id));return cur.fetchall()
class ResearchRequest(BaseModel):
    supplier_id:int
    product_ids:list[int]=Field(default_factory=list,max_length=500)
    group_id:Optional[int]=None
    start:date
    end:date
    branches:Optional[list[str]]=None
@app.post('/api/research',dependencies=P)
def investigate(body:ResearchRequest):
    ids=body.product_ids
    if body.group_id:
        with connect() as conn,conn.cursor() as cur:
            cur.execute('SELECT product_id FROM product_group_members WHERE group_id=%s',(body.group_id,));ids=list(set(ids+[r['product_id'] for r in cur.fetchall()]))
    return research(body.supplier_id,ids,body.start,body.end,body.branches)

@app.get('/api/mail',dependencies=P)
def mail():
    with connect() as conn,conn.cursor() as cur:
        cur.execute("SELECT id,email,provider,enabled,last_uid FROM mail_accounts ORDER BY id");accounts=cur.fetchall()
        cur.execute('SELECT id,account_id,local_time,enabled,last_enqueued_date FROM scan_schedules ORDER BY local_time');schedules=cur.fetchall()
        cur.execute('SELECT id,account_id,trigger_type,status,scheduled_at,finished_at,error_message,result FROM scan_jobs ORDER BY id DESC LIMIT 100');return {'accounts':accounts,'schedules':schedules,'jobs':cur.fetchall()}
class Schedule(BaseModel):
    local_time:time
    enabled:bool=True
@app.post('/api/mail/{account_id}/schedule',dependencies=P)
def schedule(account_id:int,body:Schedule):
    if body.local_time.tzinfo or body.local_time.second or body.local_time.microsecond:raise ValueError('Saat HH:MM formatında olmalı')
    with connect() as conn,conn.cursor() as cur:
        cur.execute("""INSERT INTO scan_schedules(account_id,local_time,enabled) VALUES(%s,%s,%s)
          ON CONFLICT(account_id,local_time,timezone) DO UPDATE SET enabled=EXCLUDED.enabled RETURNING id""",(account_id,body.local_time,body.enabled));return cur.fetchone()
@app.post('/api/mail/{account_id}/scan',dependencies=P,status_code=202)
def scan(account_id:int):
    with connect() as conn,conn.cursor() as cur:
        cur.execute('SELECT id FROM mail_accounts WHERE id=%s AND enabled',(account_id,))
        if not cur.fetchone():raise HTTPException(409,'E-posta hesabı etkin değil')
        cur.execute("""INSERT INTO scan_jobs(account_id,trigger_type) VALUES(%s,'manual') ON CONFLICT(account_id) WHERE status IN ('pending','running') DO NOTHING RETURNING id""",(account_id,));row=cur.fetchone()
        return {'queued':row is not None,'job':row}
