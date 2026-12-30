CREATE TABLE IF NOT EXISTS lab_changes (
    change_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id bigint NOT NULL REFERENCES triage_runs,
    target jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL DEFAULT clock_timestamp() + interval '10 minutes',
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    state text NOT NULL DEFAULT 'pending' CHECK (state IN
        ('pending','expired','stale','rejected','revision_requested','executing',
         'verifying','unverified','verified','failed'))
);
CREATE INDEX IF NOT EXISTS lab_changes_by_run ON lab_changes (run_id, created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS lab_active_change ON lab_changes ((target->>'uid'))
    WHERE state IN ('pending','executing','verifying','unverified');

CREATE TABLE IF NOT EXISTS lab_change_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    change_id uuid NOT NULL REFERENCES lab_changes,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor text NOT NULL,
    event text NOT NULL,
    detail text NOT NULL
);
