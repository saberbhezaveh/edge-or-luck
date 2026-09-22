-- 0001_initial: the trading record.
--
-- Conventions
--   * Every timestamp is UTC ISO-8601 with a trailing Z, e.g. 2026-09-22T14:30:00.123Z.
--     The CHECKs reject naive and local-time strings.
--   * JSON columns are validated with json_valid().
--   * STRICT tables: SQLite enforces the declared column types.
--   * Records of what the system saw, decided, predicted, sent and received are
--     APPEND-ONLY. Triggers at the bottom refuse UPDATE and DELETE on them. A
--     correction is a new row, never an edit. Only `runs` (its end state) and
--     `daily_pnl` (a derived report) may change.
--
-- Action vocabulary (decisions.action)
--   LONG / SHORT        open a position              (BUY / SELL)
--   WAIT / NO_TRADE     deliberately do nothing      (HOLD)
--   ABSTAIN             not enough to decide         ("I don't know")
--   EXIT                close an existing position
--   DATA_ERROR          the data failed validation; nothing was decided


-- ---------------------------------------------------------------- provenance

CREATE TABLE configs (
    hash        TEXT PRIMARY KEY CHECK (length(hash) = 64),       -- sha256 of the config file
    content     TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                CHECK (created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z')
) STRICT;

CREATE TABLE runs (
    id           INTEGER PRIMARY KEY,
    kind         TEXT NOT NULL CHECK (kind IN ('paper', 'live', 'backtest', 'scan', 'research', 'test')),
    started_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                 CHECK (started_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    finished_at  TEXT CHECK (finished_at IS NULL OR finished_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    status       TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'finished', 'failed', 'aborted')),
    git_commit   TEXT CHECK (git_commit IS NULL OR length(git_commit) = 40),
    git_dirty    INTEGER NOT NULL DEFAULT 0 CHECK (git_dirty IN (0, 1)),
    config_hash  TEXT REFERENCES configs (hash),
    log_run_id   TEXT,                                            -- the run id in the log file (core/logging_setup.py)
    host         TEXT,
    notes        TEXT,
    CHECK (finished_at IS NULL OR finished_at >= started_at),
    CHECK ((status = 'running') = (finished_at IS NULL))
) STRICT;


-- ---------------------------------------------------------------- the market as seen

CREATE TABLE regimes (
    id                 INTEGER PRIMARY KEY,
    run_id             INTEGER NOT NULL REFERENCES runs (id),
    as_of              TEXT NOT NULL CHECK (as_of GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    scope              TEXT NOT NULL CHECK (scope IN ('market', 'sector', 'symbol', 'intraday')),
    key                TEXT NOT NULL,                             -- 'US', 'XLK', 'AAPL', ...
    label              TEXT NOT NULL,                             -- BULL, BEAR, SIDEWAYS, HIGH_VOLATILITY, UNKNOWN, ...
    score              REAL CHECK (score IS NULL OR score BETWEEN -100 AND 100),
    confidence         REAL CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
    volatility_regime  TEXT,
    inputs             TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(inputs))
) STRICT;


-- ---------------------------------------------------------------- deciding

CREATE TABLE decisions (
    id              INTEGER PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES runs (id),
    symbol          TEXT NOT NULL CHECK (symbol = upper(symbol) AND length(symbol) BETWEEN 1 AND 10),
    decided_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                    CHECK (decided_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    bar_timestamp   TEXT CHECK (bar_timestamp IS NULL OR bar_timestamp GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    data_as_of      TEXT CHECK (data_as_of IS NULL OR data_as_of GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    action          TEXT NOT NULL CHECK (action IN ('LONG', 'SHORT', 'WAIT', 'NO_TRADE', 'ABSTAIN', 'EXIT', 'DATA_ERROR')),
    candidate       TEXT CHECK (candidate IS NULL OR candidate IN ('LONG', 'SHORT', 'NEUTRAL')),
    score           REAL CHECK (score IS NULL OR score BETWEEN -100 AND 100),
    confidence      REAL CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
    setup           TEXT,                                         -- breakout, pullback, reversal, range (phase 4)
    regime_id       INTEGER REFERENCES regimes (id),
    reasons         TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(reasons) AND json_type(reasons) = 'array'),
    details         TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(details) AND json_type(details) = 'object'),
    CHECK (data_as_of IS NULL OR data_as_of <= decided_at)       -- no decision on data from the future
) STRICT;

CREATE INDEX decisions_symbol_time ON decisions (symbol, decided_at);
CREATE INDEX decisions_run ON decisions (run_id);


-- The BrainSignal contract (phase 4): every brain speaks the same language.
CREATE TABLE brain_signals (
    id           INTEGER PRIMARY KEY,
    run_id       INTEGER NOT NULL REFERENCES runs (id),
    decision_id  INTEGER REFERENCES decisions (id),               -- the decision it fed, if any
    brain        TEXT NOT NULL,                                   -- technical, regime, fundamental, macro, news, ...
    version      TEXT NOT NULL,
    symbol       TEXT NOT NULL CHECK (symbol = upper(symbol)),
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                 CHECK (created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    data_as_of   TEXT NOT NULL CHECK (data_as_of GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    direction    TEXT NOT NULL CHECK (direction IN ('LONG', 'SHORT', 'NEUTRAL')),
    score        REAL NOT NULL CHECK (score BETWEEN -100 AND 100),
    confidence   REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    horizon      TEXT,                                            -- e.g. 'intraday', '5d'
    abstain      INTEGER NOT NULL DEFAULT 0 CHECK (abstain IN (0, 1)),
    reasons      TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(reasons) AND json_type(reasons) = 'array'),
    sources      TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(sources) AND json_type(sources) = 'array'),
    CHECK (abstain = 0 OR direction = 'NEUTRAL'),                 -- "I don't know" has no direction
    CHECK (data_as_of <= created_at)
) STRICT;

CREATE INDEX brain_signals_decision ON brain_signals (decision_id);
CREATE INDEX brain_signals_symbol_time ON brain_signals (symbol, created_at);


-- Written before any order, never edited. Also written for WAIT / NO_TRADE
-- decisions, so the system can later ask "what would have happened".
CREATE TABLE predictions (
    id             INTEGER PRIMARY KEY,
    decision_id    INTEGER NOT NULL UNIQUE REFERENCES decisions (id),
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                   CHECK (created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    direction      TEXT NOT NULL CHECK (direction IN ('LONG', 'SHORT', 'NEUTRAL')),
    hypothetical   INTEGER NOT NULL DEFAULT 0 CHECK (hypothetical IN (0, 1)),   -- 1 for a trade not taken
    reference      REAL NOT NULL CHECK (reference > 0),             -- price the prediction is measured from
    target         REAL CHECK (target IS NULL OR target > 0),
    stop           REAL CHECK (stop IS NULL OR stop > 0),
    horizon_until  TEXT NOT NULL CHECK (horizon_until GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    confidence     REAL CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
    rationale      TEXT NOT NULL,
    CHECK (horizon_until > created_at),
    CHECK (direction != 'LONG'  OR ((target IS NULL OR target > reference) AND (stop IS NULL OR stop < reference))),
    CHECK (direction != 'SHORT' OR ((target IS NULL OR target < reference) AND (stop IS NULL OR stop > reference)))
) STRICT;


-- The label, attached once the horizon has passed (phase 3, outcome labeler).
CREATE TABLE outcomes (
    id                INTEGER PRIMARY KEY,
    prediction_id     INTEGER NOT NULL UNIQUE REFERENCES predictions (id),
    labeled_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                      CHECK (labeled_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    resolved_at       TEXT NOT NULL CHECK (resolved_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    exit_reason       TEXT NOT NULL CHECK (exit_reason IN ('target', 'stop', 'horizon', 'manual', 'no_fill')),
    exit_price        REAL CHECK (exit_price IS NULL OR exit_price > 0),
    return_pct        REAL,
    r_multiple        REAL,
    max_favorable_pct REAL,
    max_adverse_pct   REAL,
    correct           INTEGER CHECK (correct IS NULL OR correct IN (0, 1)),
    CHECK (labeled_at >= resolved_at)
) STRICT;


-- The Risk Engine's vetoes: which rule stopped which decision, and by how much.
CREATE TABLE risk_vetoes (
    id           INTEGER PRIMARY KEY,
    decision_id  INTEGER NOT NULL REFERENCES decisions (id),
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                 CHECK (created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    rule         TEXT NOT NULL,                                   -- max_daily_loss, sector_limit, kill_switch, ...
    limit_value  REAL,
    actual_value REAL,
    detail       TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(detail))
) STRICT;

CREATE INDEX risk_vetoes_decision ON risk_vetoes (decision_id);
CREATE INDEX risk_vetoes_rule ON risk_vetoes (rule);


-- ---------------------------------------------------------------- executing

-- The order as intended. Its life (accepted, filled, canceled, ...) is in
-- order_events; the executions are in fills.
CREATE TABLE orders (
    id               INTEGER PRIMARY KEY,
    decision_id      INTEGER NOT NULL REFERENCES decisions (id),
    parent_id        INTEGER REFERENCES orders (id),              -- bracket legs point at their parent
    client_order_id  TEXT NOT NULL UNIQUE,                        -- deterministic from the decision: no duplicates
    broker_order_id  TEXT UNIQUE,
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                     CHECK (created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    symbol           TEXT NOT NULL CHECK (symbol = upper(symbol)),
    side             TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    order_type       TEXT NOT NULL CHECK (order_type IN ('market', 'limit', 'stop', 'stop_limit', 'trailing_stop')),
    order_class      TEXT NOT NULL DEFAULT 'simple' CHECK (order_class IN ('simple', 'bracket', 'oco', 'oto')),
    time_in_force    TEXT NOT NULL CHECK (time_in_force IN ('day', 'gtc', 'ioc', 'fok', 'opg', 'cls')),
    qty              REAL NOT NULL CHECK (qty > 0),
    limit_price      REAL CHECK (limit_price IS NULL OR limit_price > 0),
    stop_price       REAL CHECK (stop_price IS NULL OR stop_price > 0),
    expected_price   REAL CHECK (expected_price IS NULL OR expected_price > 0),   -- for slippage
    dry_run          INTEGER NOT NULL DEFAULT 0 CHECK (dry_run IN (0, 1)),
    CHECK (order_type NOT IN ('limit', 'stop_limit') OR limit_price IS NOT NULL),
    CHECK (order_type NOT IN ('stop', 'stop_limit') OR stop_price IS NOT NULL)
) STRICT;

CREATE INDEX orders_decision ON orders (decision_id);
CREATE INDEX orders_symbol_time ON orders (symbol, created_at);


-- Alpaca trade_updates, as received.
CREATE TABLE order_events (
    id             INTEGER PRIMARY KEY,
    order_id       INTEGER NOT NULL REFERENCES orders (id),
    at             TEXT NOT NULL CHECK (at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    event          TEXT NOT NULL CHECK (event IN (
                       'submitted', 'pending_new', 'new', 'accepted', 'partial_fill', 'fill',
                       'pending_cancel', 'canceled', 'expired', 'done_for_day', 'pending_replace', 'replaced',
                       'rejected', 'stopped', 'suspended', 'calculated',
                       'order_cancel_rejected', 'order_replace_rejected')),
    filled_qty     REAL CHECK (filled_qty IS NULL OR filled_qty >= 0),
    raw            TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(raw))
) STRICT;

CREATE INDEX order_events_order_time ON order_events (order_id, at, id);


CREATE TABLE fills (
    id              INTEGER PRIMARY KEY,
    order_id        INTEGER NOT NULL REFERENCES orders (id),
    broker_fill_id  TEXT UNIQUE,
    at              TEXT NOT NULL CHECK (at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    qty             REAL NOT NULL CHECK (qty > 0),
    price           REAL NOT NULL CHECK (price > 0),
    fee             REAL NOT NULL DEFAULT 0 CHECK (fee >= 0)
) STRICT;

CREATE INDEX fills_order ON fills (order_id);


-- Snapshots: the broker's view and ours, for reconciliation (phase 8).
CREATE TABLE positions (
    id              INTEGER PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES runs (id),
    as_of           TEXT NOT NULL CHECK (as_of GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    source          TEXT NOT NULL CHECK (source IN ('broker', 'local')),
    symbol          TEXT NOT NULL CHECK (symbol = upper(symbol)),
    qty             REAL NOT NULL,                                -- negative = short
    avg_entry       REAL CHECK (avg_entry IS NULL OR avg_entry > 0),
    market_value    REAL,
    unrealized_pnl  REAL,
    UNIQUE (run_id, as_of, source, symbol)
) STRICT;


-- ---------------------------------------------------------------- results

-- A derived report, one row per trading day and account. The only record
-- that may be recomputed.
CREATE TABLE daily_pnl (
    session_date      TEXT NOT NULL CHECK (session_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    account_mode      TEXT NOT NULL CHECK (account_mode IN ('paper', 'live', 'backtest')),
    run_id            INTEGER REFERENCES runs (id),
    starting_equity   REAL NOT NULL CHECK (starting_equity > 0),
    ending_equity     REAL NOT NULL CHECK (ending_equity >= 0),
    realized_pnl      REAL NOT NULL DEFAULT 0,
    unrealized_pnl    REAL NOT NULL DEFAULT 0,
    fees              REAL NOT NULL DEFAULT 0 CHECK (fees >= 0),
    trades            INTEGER NOT NULL DEFAULT 0 CHECK (trades >= 0),
    vetoes            INTEGER NOT NULL DEFAULT 0 CHECK (vetoes >= 0),
    max_intraday_drawdown_pct REAL,
    computed_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                      CHECK (computed_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    PRIMARY KEY (session_date, account_mode)
) STRICT;


-- ---------------------------------------------------------------- the LLM

CREATE TABLE llm_calls (
    id              INTEGER PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES runs (id),
    decision_id     INTEGER REFERENCES decisions (id),
    started_at      TEXT NOT NULL CHECK (started_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z'),
    latency_ms      INTEGER CHECK (latency_ms IS NULL OR latency_ms >= 0),
    provider        TEXT NOT NULL,                                -- ollama, lmstudio, mlx
    model           TEXT NOT NULL,
    prompt_name     TEXT NOT NULL,
    prompt_version  TEXT NOT NULL,
    input           TEXT NOT NULL,
    output          TEXT,
    parsed          TEXT CHECK (parsed IS NULL OR json_valid(parsed)),
    valid           INTEGER NOT NULL DEFAULT 0 CHECK (valid IN (0, 1)),    -- schema-valid and consistent with the data
    tokens_in       INTEGER CHECK (tokens_in IS NULL OR tokens_in >= 0),
    tokens_out      INTEGER CHECK (tokens_out IS NULL OR tokens_out >= 0),
    error           TEXT,
    CHECK (valid = 0 OR parsed IS NOT NULL)
) STRICT;


-- ---------------------------------------------------------------- guarantees

-- An order needs a prediction for its decision that was written before it.
CREATE TRIGGER orders_need_an_earlier_prediction
BEFORE INSERT ON orders
WHEN NOT EXISTS (
    SELECT 1 FROM predictions p
    WHERE p.decision_id = NEW.decision_id AND p.created_at <= NEW.created_at AND p.hypothetical = 0
)
BEGIN
    SELECT RAISE(ABORT, 'order rejected: no prediction was recorded for this decision before the order');
END;

-- Only decisions to trade can place orders.
CREATE TRIGGER orders_only_for_trading_decisions
BEFORE INSERT ON orders
WHEN (SELECT action FROM decisions WHERE id = NEW.decision_id) NOT IN ('LONG', 'SHORT', 'EXIT')
BEGIN
    SELECT RAISE(ABORT, 'order rejected: its decision is not LONG, SHORT or EXIT');
END;

-- Fills can never add up to more than the order.
CREATE TRIGGER fills_cannot_exceed_the_order
BEFORE INSERT ON fills
WHEN (SELECT COALESCE(SUM(qty), 0) FROM fills WHERE order_id = NEW.order_id) + NEW.qty
     > (SELECT qty FROM orders WHERE id = NEW.order_id) + 1e-9
BEGIN
    SELECT RAISE(ABORT, 'fill rejected: fills would exceed the order quantity');
END;

-- A run's identity never changes; only how it ended.
CREATE TRIGGER runs_identity_is_fixed
BEFORE UPDATE OF id, kind, started_at, git_commit, git_dirty, config_hash, log_run_id ON runs
BEGIN
    SELECT RAISE(ABORT, 'runs: only status, finished_at, host and notes may change');
END;

CREATE TRIGGER runs_are_never_deleted BEFORE DELETE ON runs
BEGIN SELECT RAISE(ABORT, 'runs are never deleted'); END;

-- Append-only records.
CREATE TRIGGER configs_append_only_update       BEFORE UPDATE ON configs       BEGIN SELECT RAISE(ABORT, 'configs is append-only'); END;
CREATE TRIGGER configs_append_only_delete       BEFORE DELETE ON configs       BEGIN SELECT RAISE(ABORT, 'configs is append-only'); END;
CREATE TRIGGER regimes_append_only_update       BEFORE UPDATE ON regimes       BEGIN SELECT RAISE(ABORT, 'regimes is append-only'); END;
CREATE TRIGGER regimes_append_only_delete       BEFORE DELETE ON regimes       BEGIN SELECT RAISE(ABORT, 'regimes is append-only'); END;
CREATE TRIGGER decisions_append_only_update     BEFORE UPDATE ON decisions     BEGIN SELECT RAISE(ABORT, 'decisions is append-only'); END;
CREATE TRIGGER decisions_append_only_delete     BEFORE DELETE ON decisions     BEGIN SELECT RAISE(ABORT, 'decisions is append-only'); END;
CREATE TRIGGER brain_signals_append_only_update BEFORE UPDATE ON brain_signals BEGIN SELECT RAISE(ABORT, 'brain_signals is append-only'); END;
CREATE TRIGGER brain_signals_append_only_delete BEFORE DELETE ON brain_signals BEGIN SELECT RAISE(ABORT, 'brain_signals is append-only'); END;
CREATE TRIGGER predictions_append_only_update   BEFORE UPDATE ON predictions   BEGIN SELECT RAISE(ABORT, 'predictions is append-only'); END;
CREATE TRIGGER predictions_append_only_delete   BEFORE DELETE ON predictions   BEGIN SELECT RAISE(ABORT, 'predictions is append-only'); END;
CREATE TRIGGER outcomes_append_only_update      BEFORE UPDATE ON outcomes      BEGIN SELECT RAISE(ABORT, 'outcomes is append-only'); END;
CREATE TRIGGER outcomes_append_only_delete      BEFORE DELETE ON outcomes      BEGIN SELECT RAISE(ABORT, 'outcomes is append-only'); END;
CREATE TRIGGER risk_vetoes_append_only_update   BEFORE UPDATE ON risk_vetoes   BEGIN SELECT RAISE(ABORT, 'risk_vetoes is append-only'); END;
CREATE TRIGGER risk_vetoes_append_only_delete   BEFORE DELETE ON risk_vetoes   BEGIN SELECT RAISE(ABORT, 'risk_vetoes is append-only'); END;
CREATE TRIGGER orders_append_only_update        BEFORE UPDATE ON orders        BEGIN SELECT RAISE(ABORT, 'orders is append-only'); END;
CREATE TRIGGER orders_append_only_delete        BEFORE DELETE ON orders        BEGIN SELECT RAISE(ABORT, 'orders is append-only'); END;
CREATE TRIGGER order_events_append_only_update  BEFORE UPDATE ON order_events  BEGIN SELECT RAISE(ABORT, 'order_events is append-only'); END;
CREATE TRIGGER order_events_append_only_delete  BEFORE DELETE ON order_events  BEGIN SELECT RAISE(ABORT, 'order_events is append-only'); END;
CREATE TRIGGER fills_append_only_update         BEFORE UPDATE ON fills         BEGIN SELECT RAISE(ABORT, 'fills is append-only'); END;
CREATE TRIGGER fills_append_only_delete         BEFORE DELETE ON fills         BEGIN SELECT RAISE(ABORT, 'fills is append-only'); END;
CREATE TRIGGER positions_append_only_update     BEFORE UPDATE ON positions     BEGIN SELECT RAISE(ABORT, 'positions is append-only'); END;
CREATE TRIGGER positions_append_only_delete     BEFORE DELETE ON positions     BEGIN SELECT RAISE(ABORT, 'positions is append-only'); END;
CREATE TRIGGER llm_calls_append_only_update     BEFORE UPDATE ON llm_calls     BEGIN SELECT RAISE(ABORT, 'llm_calls is append-only'); END;
CREATE TRIGGER llm_calls_append_only_delete     BEFORE DELETE ON llm_calls     BEGIN SELECT RAISE(ABORT, 'llm_calls is append-only'); END;


-- ---------------------------------------------------------------- views

-- Where each order stands now: its latest event and how much has filled.
CREATE VIEW order_status AS
SELECT
    o.id AS order_id,
    o.client_order_id,
    o.symbol,
    o.side,
    o.qty,
    COALESCE((SELECT e.event FROM order_events e WHERE e.order_id = o.id ORDER BY e.at DESC, e.id DESC LIMIT 1), 'created') AS status,
    COALESCE((SELECT SUM(f.qty) FROM fills f WHERE f.order_id = o.id), 0) AS filled_qty,
    o.qty - COALESCE((SELECT SUM(f.qty) FROM fills f WHERE f.order_id = o.id), 0) AS remaining_qty,
    (SELECT SUM(f.qty * f.price) / SUM(f.qty) FROM fills f WHERE f.order_id = o.id) AS avg_fill_price,
    o.expected_price
FROM orders o;

-- Every decision with what it predicted and what then happened, including the
-- trades that were not taken.
CREATE VIEW decision_journal AS
SELECT
    d.id AS decision_id,
    d.run_id,
    d.symbol,
    d.decided_at,
    d.action,
    d.score,
    d.confidence,
    p.id AS prediction_id,
    p.direction AS predicted_direction,
    p.hypothetical,
    p.reference,
    p.target,
    p.stop,
    p.horizon_until,
    o.exit_reason,
    o.return_pct,
    o.r_multiple,
    o.correct,
    (SELECT COUNT(*) FROM risk_vetoes v WHERE v.decision_id = d.id) AS vetoes
FROM decisions d
LEFT JOIN predictions p ON p.decision_id = d.id
LEFT JOIN outcomes o ON o.prediction_id = p.id;
