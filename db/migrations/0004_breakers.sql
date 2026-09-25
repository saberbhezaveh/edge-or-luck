-- 0004_breakers: every automatic stop leaves a record of itself.
--
-- `risk_vetoes` already records a rule that refused one decision, but a
-- breaker can fire with no decision in front of it: stale data and repeated
-- API errors are conditions of the system, not judgements about a trade. They
-- need a home that does not require a decision_id.
--
-- `tier` is the whole design. A breaker that stops the system until the
-- condition clears, one that locks the rest of the session, and one that
-- throws the kill switch are three different promises, and the report
-- "How often and why did Risk stop the AI" is unreadable if they are one column.

CREATE TABLE breaker_events (
    id           INTEGER PRIMARY KEY,
    run_id       INTEGER REFERENCES runs (id),           -- NULL: fired outside a recorded run
    at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                 CHECK (at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    breaker      TEXT NOT NULL,
    tier         TEXT NOT NULL CHECK (tier IN ('condition', 'session', 'kill')),
    reason       TEXT NOT NULL,
    limit_value  REAL,
    actual_value REAL,
    detail       TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(detail))
) STRICT;

CREATE INDEX breaker_events_at ON breaker_events (at);

CREATE TRIGGER breaker_events_append_only_update BEFORE UPDATE ON breaker_events
BEGIN SELECT RAISE(ABORT, 'breaker_events is append-only'); END;
CREATE TRIGGER breaker_events_append_only_delete BEFORE DELETE ON breaker_events
BEGIN SELECT RAISE(ABORT, 'breaker_events is append-only'); END;
