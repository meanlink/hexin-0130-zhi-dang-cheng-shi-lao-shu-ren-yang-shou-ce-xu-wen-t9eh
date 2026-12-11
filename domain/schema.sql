-- Current tree-plot and immutable revision evidence.
CREATE TABLE street_plots (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    district TEXT NOT NULL CHECK (length(district) BETWEEN 1 AND 500),
    species TEXT NOT NULL CHECK (length(species) BETWEEN 1 AND 500),
    trees INTEGER NOT NULL CHECK (trees BETWEEN 1 AND 100),
    season TEXT NOT NULL CHECK (season IN ('spring', 'summer', 'autumn', 'winter')),
    water_active INTEGER NOT NULL CHECK (water_active IN (0, 1)),
    posted_plate TEXT NOT NULL CHECK (length(posted_plate) BETWEEN 1 AND 500)
);
CREATE INDEX street_plots_lookup
    ON street_plots (district, withdrawn, code);
CREATE TABLE street_plots_revisions (
    code TEXT NOT NULL
        REFERENCES street_plots(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER street_plots_revision_increments
BEFORE UPDATE ON street_plots
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER street_plots_no_restore_on_update
BEFORE UPDATE ON street_plots
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
