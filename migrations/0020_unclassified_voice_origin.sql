-- 0020_unclassified_voice_origin.sql
--
-- Adds voice origin tracking to unclassified rows (ticket 33).
-- When a voice note fails classification, it's held as Unclassified.
-- A later /retry must honor the voice origin and require confirmation.
--
-- Adds two nullable columns:
-- - from_voice: whether the original message was voice (NULL = typed/unknown)
-- - transcript: the verbatim transcription if from_voice=True (NULL otherwise)
--
-- The migration runner (core/db.py) wraps this file's statements in one
-- atomic transaction with schema_version bookkeeping, so applying this
-- migration and recording it can never be split by a crash.

ALTER TABLE unclassified ADD COLUMN from_voice INTEGER DEFAULT 0;
ALTER TABLE unclassified ADD COLUMN transcript TEXT;
