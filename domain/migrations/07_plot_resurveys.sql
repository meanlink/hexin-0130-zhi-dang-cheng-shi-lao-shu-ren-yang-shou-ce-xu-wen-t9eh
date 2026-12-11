-- One liaison resurvey per district and day. The unique constraint makes
-- concurrent or retried decisions converge on the same single dispatch.
CREATE TABLE plot_resurveys (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    district TEXT NOT NULL CHECK (length(district) BETWEEN 1 AND 500),
    visit_day INTEGER NOT NULL CHECK (visit_day BETWEEN 20200101 AND 21000101),
    plot TEXT NOT NULL REFERENCES street_plots(code)
        CHECK (length(plot) BETWEEN 1 AND 500),
    depth_mm INTEGER NOT NULL CHECK (depth_mm BETWEEN 1 AND 1000000),
    reason TEXT NOT NULL CHECK (length(reason) BETWEEN 1 AND 500),
    decided_by TEXT NOT NULL CHECK (decided_by IN ('admin','operator','viewer')),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (district, visit_day)
);
CREATE INDEX plot_resurveys_plot_day
    ON plot_resurveys (plot, visit_day);
