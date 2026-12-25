# Avantage Invoice Center — initial service
This branch is experimental and must not be merged into production yet.
The API uses the real PaddleOCRVL pipeline, not mock data. The exact VL 1.6 model and compatible PaddlePaddle runtime must be pinned and verified before deployment; the default pipeline is not proof of version 1.6.
Install the compatible CPU/GPU PaddlePaddle runtime using the official PaddleOCR instructions, then install requirements.txt.
Set OCR_API_TOKEN as a server environment secret. Run uvicorn app:app --host 127.0.0.1 --port 8000.
POST /ocr accepts multipart file with Bearer authentication, returns raw OCR pages requiring review.
No credentials or real invoices belong in this public repository.
Next: model pinning, integration tests, private PostgreSQL storage, email OAuth/IMAP ingestion, persistent scheduler and deduplication, invoice validation, authenticated UI integration and removal of legacy OCR after acceptance testing.
