"""Initial OCR service. No synthetic results."""
import os, secrets, tempfile, threading
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Header, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Avantage Invoice OCR")
app.add_middleware(CORSMiddleware, allow_origins=["https://mfatihdumluu-eng.github.io"], allow_methods=["GET","POST"], allow_headers=["Authorization"])
lock = threading.Lock()
pipeline = None

def recognize(path):
    global pipeline
    with lock:
        if pipeline is None:
            from paddleocr import PaddleOCRVL
            pipeline = PaddleOCRVL()
        return [r.json for r in pipeline.predict(input=path)]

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
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/("document"+suffix)
        path.write_bytes(data)
        try:
            pages=await run_in_threadpool(recognize,str(path))
        except Exception:
            raise HTTPException(503,"OCR failed; no result generated")
    if not pages:
        raise HTTPException(422,"No OCR pages returned")
    return {"status":"needs_review","pages":pages}
