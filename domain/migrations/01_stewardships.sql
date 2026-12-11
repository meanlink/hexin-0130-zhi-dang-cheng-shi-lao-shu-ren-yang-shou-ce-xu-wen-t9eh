-- Current stewardship and immutable revision evidence.
CREATE TABLE stewardships (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    plot TEXT NOT NULL REFERENCES street_plots(code) CHECK (length(plot) BETWEEN 1 AND 500),
    alias TEXT NOT NULL CHECK (length(alias) BETWEEN 1 AND 500),
    starts INTEGER NOT NULL CHECK (starts BETWEEN 20200101 AND 21000101),
    expires INTEGER NOT NULL CHECK (expires BETWEEN 20200101 AND 21000101),
    state TEXT NOT NULL CHECK (state IN ('active', 'paused', 'ended')),
    liaison TEXT NOT NULL CHECK (length(liaison) BETWEEN 1 AND 500),
    visited_plot INTEGER NOT NULL CHECK (visited_plot IN (0, 1))
);
CREATE INDEX stewardships_lookup
    ON stewardships (plot, withdrawn, code);
CREATE TABLE stewardships_revisions (
    code TEXT NOT NULL
        REFERENCES stewardships(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER stewardships_revision_increments
BEFORE UPDATE ON stewardships
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER stewardships_no_restore_on_update
BEFORE UPDATE ON stewardships
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
