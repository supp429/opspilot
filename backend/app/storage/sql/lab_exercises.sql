-- Exercise approvals are independent of repair approvals and investigation history.
CREATE TABLE IF NOT EXISTS lab_exercises (
    exercise_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    target jsonb NOT NULL,
    state text NOT NULL DEFAULT 'pending' CHECK (state IN
        ('pending','cancelled','expired','stale','executing','started','unknown','failed')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL DEFAULT clock_timestamp() + interval '10 minutes',
    decision text CHECK (decision IN ('cancel','confirm')),
    decided_at timestamptz,
    finished_at timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_exercise ON lab_exercises ((target->>'uid'))
    WHERE state IN ('pending', 'executing');
