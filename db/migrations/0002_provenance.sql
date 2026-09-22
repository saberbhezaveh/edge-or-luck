-- 0002_provenance: exactly which code, config and libraries made each decision.
--
-- A run already records its git commit, whether the tree was dirty, and the
-- sha256 of its config (with the config's text in `configs`). A dirty flag
-- alone cannot say WHAT was different, so a dirty run also stores its patch
-- against the commit -- tracked changes and untracked files, never ignored ones
-- such as .env. The commit, the patch and the config together rebuild the exact
-- source tree the run executed (db/provenance.py reconstruct). The library
-- versions are recorded because they change numbers too: pandas 2 and 3 already
-- differ in this project.

CREATE TABLE code_patches (
    hash        TEXT PRIMARY KEY CHECK (length(hash) = 64),       -- sha256 of the patch
    patch       TEXT NOT NULL,                                    -- git diff against the run's commit
    files       TEXT NOT NULL CHECK (json_valid(files) AND json_type(files) = 'array'),
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                CHECK (created_at GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]*Z')
) STRICT;

CREATE TRIGGER code_patches_append_only_update BEFORE UPDATE ON code_patches BEGIN SELECT RAISE(ABORT, 'code_patches is append-only'); END;
CREATE TRIGGER code_patches_append_only_delete BEFORE DELETE ON code_patches BEGIN SELECT RAISE(ABORT, 'code_patches is append-only'); END;

ALTER TABLE runs ADD COLUMN code_patch_hash TEXT REFERENCES code_patches (hash);
ALTER TABLE runs ADD COLUMN config_path TEXT;
ALTER TABLE runs ADD COLUMN environment TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(environment));

-- The provenance columns belong to the run's identity: once written, fixed.
DROP TRIGGER runs_identity_is_fixed;
CREATE TRIGGER runs_identity_is_fixed
BEFORE UPDATE OF id, kind, started_at, git_commit, git_dirty, config_hash, log_run_id,
                 code_patch_hash, config_path, environment ON runs
BEGIN
    SELECT RAISE(ABORT, 'runs: only status, finished_at, host and notes may change');
END;

-- A dirty run must carry the patch that says what was dirty.
CREATE TRIGGER runs_dirty_needs_a_patch
BEFORE INSERT ON runs
WHEN NEW.git_dirty = 1 AND NEW.code_patch_hash IS NULL
BEGIN
    SELECT RAISE(ABORT, 'runs: a dirty tree must be recorded with its patch');
END;

-- Every decision with the exact version behind it.
CREATE VIEW decision_provenance AS
SELECT
    d.id               AS decision_id,
    d.symbol,
    d.decided_at,
    d.action,
    r.id               AS run_id,
    r.kind             AS run_kind,
    r.started_at       AS run_started_at,
    r.git_commit,
    r.git_dirty,
    r.code_patch_hash,
    (SELECT files FROM code_patches p WHERE p.hash = r.code_patch_hash) AS patched_files,
    r.config_hash,
    r.config_path,
    r.environment
FROM decisions d
JOIN runs r ON r.id = d.run_id;
