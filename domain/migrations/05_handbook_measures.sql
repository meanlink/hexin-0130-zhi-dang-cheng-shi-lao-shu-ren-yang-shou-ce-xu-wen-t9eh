-- Sparse depth index: only entries whose keywords carry a measured depth
-- appear here, so a depth lookup never loads the full handbook into memory.
-- measure_mm always stores the canonical whole-millimeter value.
CREATE TABLE handbook_measures (
    entry TEXT NOT NULL
        REFERENCES handbook_entries(code),
    measure_mm INTEGER NOT NULL CHECK (measure_mm BETWEEN 1 AND 1000000),
    PRIMARY KEY (entry, measure_mm)
);
CREATE INDEX handbook_measures_depth
    ON handbook_measures (measure_mm);
