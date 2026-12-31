CREATE TABLE IF NOT EXISTS engine_meta (
    key   text PRIMARY KEY,
    value text NOT NULL
);
INSERT INTO engine_meta (key, value) VALUES ('schema_family', 'atlas-engine')
ON CONFLICT (key) DO NOTHING;
