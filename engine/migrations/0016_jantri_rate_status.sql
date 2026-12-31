-- Every reading carries the hash of the page it came from, and combinations the site rejects are recorded as no_data.
ALTER TABLE jantri_rate ADD COLUMN status text NOT NULL DEFAULT 'ok' CHECK (status IN ('ok', 'no_data'));
ALTER TABLE jantri_rate ADD COLUMN page_sha256 text;
