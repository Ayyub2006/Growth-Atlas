-- How valuable a village is to collect first: number of GujRERA project addresses that mention it.
ALTER TABLE jantri_node ADD COLUMN value_score integer NOT NULL DEFAULT 0;
