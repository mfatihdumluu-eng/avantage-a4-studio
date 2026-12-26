-- Explicit reviewed invoice-line pricing basis; never infer a case size from a label.
CREATE TABLE IF NOT EXISTS invoice_price_basis (
  observation_id bigint PRIMARY KEY REFERENCES product_price_observations(id),
  unit text NOT NULL CHECK(unit IN ('adet','koli','kg','g','l','ml')),
  pack_size numeric(18,6) CHECK(pack_size > 0),
  free_sample boolean NOT NULL DEFAULT false,
  reviewed_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((unit='koli' AND pack_size IS NOT NULL) OR (unit<>'koli' AND pack_size IS NULL))
);
