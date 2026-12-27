-- Each import is one complete, transactional sample snapshot.
CREATE TABLE IF NOT EXISTS operational_state (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    revision bigint NOT NULL DEFAULT 0,
    sample_time timestamp,
    imported_at timestamptz
);
INSERT INTO operational_state DEFAULT VALUES ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS records (
    record_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    record_type text NOT NULL,
    source text NOT NULL,
    source_id text NOT NULL CHECK (source_id <> ''),
    cluster_id text,
    environment text,
    title text NOT NULL,
    severity text,
    status text,
    attributes jsonb NOT NULL,
    advisory_record_id bigint REFERENCES records,
    present boolean NOT NULL DEFAULT true,
    position integer NOT NULL,
    version integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (source, record_type, source_id, cluster_id),
    CHECK ((record_type = 'cve_assessment') = (advisory_record_id IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS records_scope ON records (record_type, environment, cluster_id) WHERE present;

CREATE TABLE IF NOT EXISTS record_history (
    record_id bigint NOT NULL REFERENCES records,
    version integer NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    snapshot jsonb NOT NULL,
    PRIMARY KEY (record_id, version)
);

-- Keep versions, history and cache invalidation in the same transaction.
CREATE OR REPLACE FUNCTION version_record() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (to_jsonb(NEW) - 'position') IS DISTINCT FROM (to_jsonb(OLD) - 'position') THEN
        NEW.version := OLD.version + 1;
        NEW.updated_at := now();
    END IF;
    RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER version_record BEFORE UPDATE ON records
    FOR EACH ROW EXECUTE FUNCTION version_record();

CREATE OR REPLACE FUNCTION capture_record() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.version <> OLD.version THEN
        INSERT INTO record_history(record_id, version, snapshot)
            VALUES (NEW.record_id, NEW.version, to_jsonb(NEW) - 'position');
    END IF;
    UPDATE operational_state SET revision = revision + 1;
    RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER capture_record AFTER INSERT OR UPDATE ON records
    FOR EACH ROW EXECUTE FUNCTION capture_record();

CREATE TABLE IF NOT EXISTS investigations (
    investigation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cluster_id text NOT NULL,
    subject_ids bigint[] NOT NULL,
    last_input text,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (cluster_id, subject_ids)
);

CREATE TABLE IF NOT EXISTS triage_runs (
    run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    investigation_id bigint NOT NULL REFERENCES investigations,
    triggered_by text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    as_of timestamp NOT NULL,
    engine text NOT NULL,
    model text,
    finding jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_by_investigation ON triage_runs (investigation_id, run_id DESC);

-- One run can concern several alerts, with other records as supporting evidence.
CREATE TABLE IF NOT EXISTS triage_evidence (
    run_id bigint NOT NULL REFERENCES triage_runs,
    record_id bigint NOT NULL,
    version integer NOT NULL,
    role text NOT NULL CHECK (role IN ('subject', 'context')),
    PRIMARY KEY (run_id, record_id),
    FOREIGN KEY (record_id, version) REFERENCES record_history
);
CREATE INDEX IF NOT EXISTS evidence_by_record ON triage_evidence (record_id, run_id DESC);
