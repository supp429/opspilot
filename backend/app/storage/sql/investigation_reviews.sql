-- Decisions belong to the assessment the engineer actually saw. A later
-- assessment gets its own review state and retains the earlier thread.
CREATE TABLE IF NOT EXISTS investigation_reviews (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint NOT NULL REFERENCES triage_runs,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor text NOT NULL,
    action text NOT NULL,
    choice text NOT NULL,
    detail text NOT NULL,
    outcome text NOT NULL
);
CREATE INDEX IF NOT EXISTS investigation_reviews_run ON investigation_reviews(run_id, id DESC);
