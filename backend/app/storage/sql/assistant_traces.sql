CREATE TABLE IF NOT EXISTS assistant_traces (
    trace_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    environment text NOT NULL,
    cluster_id text,
    answer text NOT NULL,
    engine text NOT NULL,
    as_of timestamp NOT NULL,
    trace jsonb NOT NULL
);
