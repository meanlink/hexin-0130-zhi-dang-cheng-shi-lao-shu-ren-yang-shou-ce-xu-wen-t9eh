-- Current handbook-entry and immutable revision evidence.
CREATE TABLE handbook_entries (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    plot TEXT NOT NULL REFERENCES street_plots(code) CHECK (length(plot) BETWEEN 1 AND 500),
    season TEXT NOT NULL CHECK (season IN ('spring', 'summer', 'autumn', 'winter')),
    matter TEXT NOT NULL CHECK (matter IN ('watering', 'inspection', 'report')),
    action_text TEXT NOT NULL CHECK (length(action_text) BETWEEN 1 AND 500),
    keywords TEXT NOT NULL CHECK (length(keywords) BETWEEN 1 AND 500),
    page INTEGER NOT NULL CHECK (page BETWEEN 1 AND 1000),
    edition INTEGER NOT NULL CHECK (edition BETWEEN 1 AND 1000),
    plot_seen INTEGER NOT NULL CHECK (plot_seen BETWEEN 1 AND 1000000)
);
CREATE INDEX handbook_entries_lookup
    ON handbook_entries (plot, withdrawn, code);
CREATE TABLE handbook_entries_revisions (
    code TEXT NOT NULL
        REFERENCES handbook_entries(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER handbook_entries_revision_increments
BEFORE UPDATE ON handbook_entries
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER handbook_entries_no_restore_on_update
BEFORE UPDATE ON handbook_entries
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
