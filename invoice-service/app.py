"""Initial OCR service. No synthetic results."""
import os, secrets, tempfile, threading
from pathlib import Path
from fastapi.responses import FileResponse
from storage import reserve_document, finish_document, fail_document
from fastapi import FastAPI, UploadFile, File, Header, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Avantage Invoice OCR")
app.add_middleware(CORSMiddleware, allow_origins=["https://mfatihdumluu-eng.github.io"], allow_methods=["GET","POST","PUT"], allow_headers=["Authorization"])
lock = threading.Lock()
pipeline = None

def recognize(path):
    global pipeline
    with lock:
        if pipeline is None:
            from paddleocr import PaddleOCRVL
            pipeline = PaddleOCRVL(pipeline_version="v1.6", device="cpu")
        return [r.json for r in pipeline.predict(input=path)]

@app.get("/")
def index():
    return FileResponse(Path(__file__).parent / "index.html")

@app.get("/health")
def health():
    return {"service":"invoice-ocr","model_loaded":pipeline is not None}

@app.post("/ocr")
async def ocr(file: UploadFile = File(...), authorization: str = Header(default="")):
    token = os.environ.get("OCR_API_TOKEN")
    if not token or not secrets.compare_digest(authorization, "Bearer "+token):
        raise HTTPException(401, "Unauthorized")
    data = await file.read(20*1024*1024+1)
    if len(data)>20*1024*1024:
        raise HTTPException(413,"File too large")
    if data.startswith(b"%PDF-"): suffix=".pdf"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"): suffix=".png"
    elif data.startswith(b"\xff\xd8\xff"): suffix=".jpg"
    else: raise HTTPException(415,"Unsupported document")
    document_id, fresh = await run_in_threadpool(reserve_document,data,Path(file.filename or "invoice").name)
    if not fresh:
        return {"status":"duplicate","document_id":document_id}
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/("document"+suffix)
        path.write_bytes(data)
        try:
            pages=await run_in_threadpool(recognize,str(path))
        except Exception:
            await run_in_threadpool(fail_document,document_id)
            raise HTTPException(503,"OCR failed; no result generated")
    if not pages:
        await run_in_threadpool(fail_document,document_id)
        raise HTTPException(422,"No OCR pages returned")
    await run_in_threadpool(finish_document,document_id,pages)
    return {"status":"needs_review","document_id":document_id,"pages":pages}

from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field
from research import research
from brand_comparison import candidates, compare_family
from storage import connect

def require_token(authorization):
    token = os.environ.get("OCR_API_TOKEN")
    if not token or not secrets.compare_digest(authorization, "Bearer "+token):
        raise HTTPException(401, "Unauthorized")

class PriceBasis(BaseModel):
    unit: Literal["adet","koli","kg","g","l","ml"]
    pack_size: Decimal | None = Field(default=None, gt=0)
    free_sample: bool = False

@app.put("/price-basis/{observation_id}")
def price_basis(observation_id: int, basis: PriceBasis, authorization: str = Header(default="")):
    require_token(authorization)
    if (basis.unit == "koli") != (basis.pack_size is not None):
        raise HTTPException(422, "Case size required only for cases")
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM approved_invoice_price_search WHERE observation_id=%s", (observation_id,))
        if not cur.fetchone():
            raise HTTPException(404, "Approved price observation not found")
        cur.execute("""INSERT INTO invoice_price_basis(observation_id,unit,pack_size,free_sample)
          VALUES (%s,%s,%s,%s) ON CONFLICT(observation_id) DO UPDATE SET
          unit=EXCLUDED.unit,pack_size=EXCLUDED.pack_size,free_sample=EXCLUDED.free_sample,reviewed_at=now()""",
          (observation_id,basis.unit,basis.pack_size,basis.free_sample))
    return {"status":"saved","observation_id":observation_id}

class ResearchRequest(BaseModel):
    supplier_id: int
    product_ids: list[int] = Field(min_length=1,max_length=100)
    date_from: date
    date_to: date
    branches: list[str] | None = None

@app.post("/research")
def research_endpoint(request: ResearchRequest, authorization: str = Header(default="")):
    require_token(authorization)
    if request.date_from > request.date_to:
        raise HTTPException(422, "Invalid date range")
    return research(request.supplier_id,request.product_ids,request.date_from,request.date_to,request.branches)

@app.get("/products/{product_id}/candidates")
def candidate_endpoint(product_id: int, authorization: str = Header(default="")):
    require_token(authorization)
    return candidates(product_id)

@app.get("/families/{family_id}/comparison")
def family_endpoint(family_id: int,date_from: date,date_to: date,authorization: str = Header(default="")):
    require_token(authorization)
    if date_from > date_to:
        raise HTTPException(422, "Invalid date range")
    return compare_family(family_id,date_from,date_to)
