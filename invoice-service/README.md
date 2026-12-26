# Avantage Invoice Center — initial service
This branch is experimental and must not be merged into production yet.
The API uses the real PaddleOCRVL pipeline, not mock data. The exact VL 1.6 model and compatible PaddlePaddle runtime must be pinned and verified before deployment; the default pipeline is not proof of version 1.6.
Install the compatible CPU/GPU PaddlePaddle runtime using the official PaddleOCR instructions, then install requirements.txt.
Set OCR_API_TOKEN as a server environment secret. Run uvicorn app:app --host 127.0.0.1 --port 8000.
POST /ocr accepts multipart file with Bearer authentication, returns raw OCR pages requiring review.
No credentials or real invoices belong in this public repository.
Next: model pinning, integration tests, private PostgreSQL storage, email OAuth/IMAP ingestion, persistent scheduler and deduplication, invoice validation, authenticated UI integration and removal of legacy OCR after acceptance testing.

Price analysis: apply 006_price_basis.sql after migrations 001–005 (001 is schema.sql). No prior pricing basis is assumed; existing observations require review. Authenticated PUT /price-basis/{observation_id} records a confirmed billing unit and case quantity (for koli). POST /research returns differences, reference records, review_required and excluded; same results for GET /families/{family_id}/comparison?date_from=...&date_to=... with reviewed family membership. GET /products/{product_id}/candidates suggests matches only. Net prices are compared by currency and normalized unit; discount and credit information is retained separately and never subtracted twice. This is a test-branch API update, not a deployed UI or database migration.
