-- Per-UTC-day health of the Jantri collector: drives the staged daily cap (promotion after clean days, demotion after trouble).
CREATE TABLE jantri_day (
    day         date    PRIMARY KEY,
    requests    integer NOT NULL DEFAULT 0,
    errors      integer NOT NULL DEFAULT 0,
    escalations integer NOT NULL DEFAULT 0,
    degraded    boolean NOT NULL DEFAULT false,
    challenge   boolean NOT NULL DEFAULT false
);
