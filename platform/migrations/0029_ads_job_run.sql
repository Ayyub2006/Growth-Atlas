-- Plan 3 A8: one row per run of the scheduled ads job (partitions, daily rollup, purge).
CREATE TABLE ads.job_run (
  id bigserial PRIMARY KEY,
  job text NOT NULL,
  started_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz NOT NULL DEFAULT now(),
  ok boolean NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX job_run_job_finished_idx ON ads.job_run (job, finished_at DESC);
GRANT SELECT ON ads.job_run TO atlas_admin;
