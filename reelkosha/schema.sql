CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS videos (
    id text PRIMARY KEY, title text NOT NULL, duration double precision NOT NULL,
    ext text NOT NULL, sample integer NOT NULL, status text NOT NULL, note text NOT NULL DEFAULT '',
    created bigint NOT NULL DEFAULT floor(extract(epoch FROM now()))::bigint
);
CREATE TABLE IF NOT EXISTS moments (
    id bigserial PRIMARY KEY, video_id text NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    start double precision NOT NULL, "end" double precision NOT NULL,
    text text NOT NULL, source text NOT NULL, stage text NOT NULL, document tsvector NOT NULL
);
CREATE INDEX IF NOT EXISTS moments_time ON moments(video_id,start);
CREATE INDEX IF NOT EXISTS moments_words ON moments USING gin(document);
CREATE TABLE IF NOT EXISTS chunks (
    moment_id bigint PRIMARY KEY REFERENCES moments(id) ON DELETE CASCADE,
    lo double precision NOT NULL, hi double precision NOT NULL, context text NOT NULL,
    embedding vector(384), encoder text
);
UPDATE videos SET status='failed', note='Indexing was interrupted. Remove this upload and try again.'
WHERE status IN ('queued','indexing');
