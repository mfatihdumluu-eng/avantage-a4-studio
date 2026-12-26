CREATE TABLE IF NOT EXISTS invoice_text_archive (document_id bigint PRIMARY KEY REFERENCES invoice_documents(id), raw_text text NOT NULL, verified_text text, extraction_version text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple',coalesce(raw_text,'') || ' ' || coalesce(verified_text,''))) STORED);
CREATE INDEX IF NOT EXISTS invoice_text_search_idx ON invoice_text_archive USING gin(search_vector);
CREATE TABLE IF NOT EXISTS invoice_text_revisions (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, document_id bigint NOT NULL REFERENCES invoice_text_archive(document_id), previous_text text, revised_text text NOT NULL, editor_id text NOT NULL, reason text, created_at timestamptz NOT NULL DEFAULT now());

