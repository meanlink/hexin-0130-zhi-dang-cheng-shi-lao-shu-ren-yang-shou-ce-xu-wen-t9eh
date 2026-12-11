-- Current handoff-note and immutable revision evidence.
CREATE TABLE handoff_notes (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    thread TEXT NOT NULL REFERENCES plot_dialogues(code) CHECK (length(thread) BETWEEN 1 AND 500),
    entry TEXT NOT NULL REFERENCES handbook_entries(code) CHECK (length(entry) BETWEEN 1 AND 500),
    edition_seen INTEGER NOT NULL CHECK (edition_seen BETWEEN 1 AND 1000),
    entry_seen INTEGER NOT NULL CHECK (entry_seen BETWEEN 1 AND 1000000),
    speaker TEXT NOT NULL CHECK (length(speaker) BETWEEN 1 AND 500),
    received_day INTEGER NOT NULL CHECK (received_day BETWEEN 20200101 AND 21000101),
    fold TEXT NOT NULL CHECK (length(fold) BETWEEN 1 AND 500)
);
CREATE INDEX handoff_notes_lookup
    ON handoff_notes (thread, withdrawn, code);
CREATE TABLE handoff_notes_revisions (
    code TEXT NOT NULL
        REFERENCES handoff_notes(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER handoff_notes_revision_increments
BEFORE UPDATE ON handoff_notes
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER handoff_notes_no_restore_on_update
BEFORE UPDATE ON handoff_notes
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
