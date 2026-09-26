-- 0005_vetoes: every refusal, under a name a report can group by.
--
-- `risk_vetoes` has existed since the first migration and was never written to.
-- The Risk Engine can now refuse a trade for seventeen different reasons and
-- none of them were recorded, so "how often and why did Risk stop the AI" had no
-- answer -- and without that answer there is no way to know which of these
-- rules earn their keep and which are decoration.
--
-- The vocabulary is closed for the same reason setups' is: a report that groups
-- by rule must not split one rule across three spellings. Adding a rule is
-- therefore a deliberate act with a migration, which is the point.

CREATE TRIGGER risk_vetoes_known_rule_insert BEFORE INSERT ON risk_vetoes
WHEN NEW.rule NOT IN (
    'kill_switch', 'circuit_breaker', 'session_rules', 'event_blackout', 'equity_non_positive',
    'no_qualified_plan', 'max_daily_loss', 'account_blocked', 'duplicate_position',
    'open_order', 'overtrading', 'sector_unmapped', 'short_borrow', 'pdt_restriction',
    'liquidity', 'correlated_risk', 'size_limits')
BEGIN
    SELECT RAISE(ABORT, 'veto rejected: unknown rule (see RULES in analysis/risk_engine.py)');
END;

-- How often each rule refused, and what the trades it refused went on to do.
-- A rule that never appears has never fired; a rule whose blocked trades would
-- mostly have won is a rule to argue with.
CREATE VIEW risk_veto_performance AS
SELECT v.rule,
       COUNT(*)                                          AS vetoes,
       COUNT(DISTINCT v.decision_id)                     AS decisions,
       MIN(v.created_at)                                 AS first_seen,
       MAX(v.created_at)                                 AS last_seen,
       SUM(o.exit_reason = 'target')                     AS blocked_would_have_hit_target,
       SUM(o.exit_reason = 'stop')                        AS blocked_would_have_stopped,
       ROUND(AVG(o.r_multiple), 3)                        AS avg_r_of_blocked
FROM risk_vetoes v
LEFT JOIN predictions p ON p.decision_id = v.decision_id AND p.hypothetical = 1
LEFT JOIN outcomes o ON o.prediction_id = p.id
GROUP BY v.rule;
