-- The scanner reports completion even when every finding was reused.
CREATE TABLE IF NOT EXISTS monitor_status (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    last_success_at timestamptz,
    failed boolean NOT NULL DEFAULT false,
    once boolean NOT NULL,
    alerts_checked integer,
    findings_saved integer
);
