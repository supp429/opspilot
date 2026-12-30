-- A volatile default assigns each existing row a different UUID. Adding a
-- column does not fire the record update trigger or change saved snapshots.
ALTER TABLE records ADD COLUMN IF NOT EXISTS record_uid uuid NOT NULL DEFAULT gen_random_uuid();
ALTER TABLE investigations ADD COLUMN IF NOT EXISTS investigation_uid uuid NOT NULL DEFAULT gen_random_uuid();
ALTER TABLE triage_runs ADD COLUMN IF NOT EXISTS run_uid uuid NOT NULL DEFAULT gen_random_uuid();
CREATE UNIQUE INDEX IF NOT EXISTS records_uid ON records(record_uid);
CREATE UNIQUE INDEX IF NOT EXISTS investigations_uid ON investigations(investigation_uid);
CREATE UNIQUE INDEX IF NOT EXISTS triage_runs_uid ON triage_runs(run_uid);
