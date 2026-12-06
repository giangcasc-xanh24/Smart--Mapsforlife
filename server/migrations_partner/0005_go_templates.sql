-- Xanh24 Go!: kho ảnh gốc + mẫu động (do /go/studio sinh ra). Idempotent. Cần 0004.
-- Ảnh gốc nằm trong partner.assets (account_id 0, status approved) → phục vụ qua /api/public/go/asset/<uuid>.
-- spec = JSON cho bộ render X24R (web/go/render.js): bố cục, font, chuyển động, hiệu ứng, chữ.

CREATE TABLE IF NOT EXISTS partner.go_sources (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  asset_id   uuid   NOT NULL REFERENCES partner.assets(id) ON DELETE RESTRICT,
  name       text   NOT NULL,
  tag        text   NOT NULL DEFAULT 'le',
  focus      jsonb,                              -- [x,y] 0..1, điểm cần giữ trong khung (tuỳ chọn)
  copy       jsonb  NOT NULL DEFAULT '{}'::jsonb,-- {title, sub, sig} gợi ý chữ cho ảnh này
  active     boolean NOT NULL DEFAULT true,
  created_by text   NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS partner.go_templates (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source_id  bigint REFERENCES partner.go_sources(id) ON DELETE SET NULL,
  name       text   NOT NULL,
  tag        text   NOT NULL DEFAULT 'le',
  kw         text[] NOT NULL DEFAULT '{}',
  spec       jsonb  NOT NULL,
  active     boolean NOT NULL DEFAULT true,
  sort       integer NOT NULL DEFAULT 0,
  created_by text   NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_go_templates_active ON partner.go_templates (active, sort, id);

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['go_sources', 'go_templates']
  LOOP
    EXECUTE format('ALTER TABLE partner.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE partner.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('REVOKE ALL ON partner.%I FROM PUBLIC, anon, authenticated', t);
  END LOOP;
END $$;

INSERT INTO partner.schema_migrations (version) VALUES ('0005_go_templates') ON CONFLICT DO NOTHING;
