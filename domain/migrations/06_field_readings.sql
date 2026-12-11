-- Append-only field readings. A plot keeps one sealed reading per day:
-- late-arriving older reports are rejected instead of overwriting it.
-- Columns added to street_plots live in migration 06 alongside their readers.
ALTER TABLE street_plots ADD COLUMN public_facing INTEGER NOT NULL DEFAULT 0
    CHECK (public_facing IN (0, 1));
CREATE TABLE field_readings (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    plot TEXT NOT NULL REFERENCES street_plots(code)
        CHECK (length(plot) BETWEEN 1 AND 500),
    reading_day INTEGER NOT NULL CHECK (reading_day BETWEEN 20200101 AND 21000101),
    depth_mm INTEGER NOT NULL CHECK (depth_mm BETWEEN 1 AND 1000000),
    reporter TEXT NOT NULL CHECK (length(reporter) BETWEEN 1 AND 500),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (plot, reading_day)
);
CREATE INDEX field_readings_day
    ON field_readings (reading_day, plot);
