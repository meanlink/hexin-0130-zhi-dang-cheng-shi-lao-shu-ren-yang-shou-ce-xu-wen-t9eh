-- Current plot-thread and immutable revision evidence.
CREATE TABLE plot_dialogues (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    stewardship TEXT NOT NULL REFERENCES stewardships(code) CHECK (length(stewardship) BETWEEN 1 AND 500),
    topic TEXT NOT NULL CHECK (length(topic) BETWEEN 1 AND 500),
    day_opened INTEGER NOT NULL CHECK (day_opened BETWEEN 20200101 AND 21000101),
    day_closed INTEGER NOT NULL CHECK (day_closed BETWEEN 20200101 AND 21000101),
    steward_seen INTEGER NOT NULL CHECK (steward_seen BETWEEN 1 AND 1000000),
    allowed_phase TEXT NOT NULL CHECK (allowed_phase IN ('handoff', 'field-note'))
);
CREATE INDEX plot_dialogues_lookup
    ON plot_dialogues (stewardship, withdrawn, code);
CREATE TABLE plot_dialogues_revisions (
    code TEXT NOT NULL
        REFERENCES plot_dialogues(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER plot_dialogues_revision_increments
BEFORE UPDATE ON plot_dialogues
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER plot_dialogues_no_restore_on_update
BEFORE UPDATE ON plot_dialogues
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
