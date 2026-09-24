-- 0003_setups: a trade has a name, and only a name the system knows.
--
-- `decisions.setup` has existed since the first migration but was never
-- written. Phase 4 names every candidate trade -- breakout, pullback, reversal
-- or range -- and the name decides where the entry and the stop belong
-- (strategies/setups.py). NULL stays legal: it means no setup fitted, and that
-- trade is planned with the old geometry. What is not legal is a name nobody
-- defined, because a report that groups by setup would silently split on a
-- typo instead of failing.

CREATE TRIGGER decisions_known_setup_insert BEFORE INSERT ON decisions
WHEN NEW.setup IS NOT NULL AND NEW.setup NOT IN ('breakout', 'pullback', 'reversal', 'range')
BEGIN
    SELECT RAISE(ABORT, 'decision rejected: unknown setup (expected breakout, pullback, reversal or range)');
END;

-- What each kind of setup actually did, once its predictions are labelled.
-- Hypothetical predictions are kept apart: a trade that was not taken cannot
-- be counted in the same column as one that was.
CREATE VIEW setup_performance AS
SELECT d.setup,
       p.hypothetical,
       COUNT(*)                                             AS decisions,
       SUM(o.exit_reason = 'no_fill')                       AS never_filled,
       SUM(o.exit_reason = 'target')                        AS hit_target,
       SUM(o.exit_reason = 'stop')                          AS hit_stop,
       ROUND(AVG(o.r_multiple), 3)                          AS avg_r,
       ROUND(SUM(o.r_multiple), 3)                          AS total_r
FROM decisions d
JOIN predictions p ON p.decision_id = d.id
JOIN outcomes o ON o.prediction_id = p.id
WHERE d.setup IS NOT NULL
GROUP BY d.setup, p.hypothetical;
