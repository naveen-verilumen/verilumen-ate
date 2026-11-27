-- Verilumen ATE — schema snapshot (SQLite-oriented)
-- Source of truth: packages/verilumen_db/models.py (SQLAlchemy create_all).
-- This file is for fresher inspection / DBA review; prefer `python -m packages.verilumen_db.cli init`.

PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

-- Core hierarchy
CREATE TABLE IF NOT EXISTS sites (
  site_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  location TEXT,
  timezone TEXT DEFAULT 'UTC',
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS testers (
  tester_id TEXT PRIMARY KEY,
  site_id TEXT NOT NULL REFERENCES sites(site_id),
  model TEXT NOT NULL,
  head_count INTEGER DEFAULT 2,
  status TEXT DEFAULT 'ACTIVE',
  installed_at TEXT
);

CREATE TABLE IF NOT EXISTS lots (
  lot_id TEXT PRIMARY KEY,
  site_id TEXT NOT NULL REFERENCES sites(site_id),
  product_code TEXT NOT NULL,
  process_node TEXT NOT NULL,
  status TEXT DEFAULT 'IN_TEST',
  target_yield_pct REAL,
  started_at TEXT,
  completed_at TEXT
);

CREATE TABLE IF NOT EXISTS wafers (
  wafer_id TEXT PRIMARY KEY,
  lot_id TEXT NOT NULL REFERENCES lots(lot_id) ON DELETE CASCADE,
  site_id TEXT NOT NULL REFERENCES sites(site_id),
  wafer_number INTEGER DEFAULT 1,
  diameter_mm INTEGER DEFAULT 300,
  status TEXT DEFAULT 'PROBING',
  caption TEXT,
  total_dies INTEGER DEFAULT 0,
  tested_dies INTEGER DEFAULT 0,
  pass_dies INTEGER DEFAULT 0,
  fail_dies INTEGER DEFAULT 0,
  retest_dies INTEGER DEFAULT 0,
  reclass_dies INTEGER DEFAULT 0,
  fpy_pct REAL,
  final_yield_pct REAL,
  bin_summary TEXT,
  started_at TEXT,
  completed_at TEXT,
  updated_at TEXT
);

CREATE TABLE IF NOT EXISTS dies (
  die_uid TEXT PRIMARY KEY,
  wafer_id TEXT NOT NULL REFERENCES wafers(wafer_id) ON DELETE CASCADE,
  lot_id TEXT NOT NULL,
  site_id TEXT NOT NULL,
  tester_id TEXT REFERENCES testers(tester_id),
  test_site_num INTEGER DEFAULT 1,
  die_label TEXT NOT NULL,
  x_coord INTEGER NOT NULL,
  y_coord INTEGER NOT NULL,
  result TEXT NOT NULL,
  hard_bin INTEGER DEFAULT 1,
  soft_bin INTEGER DEFAULT 1,
  fail_code TEXT,
  test_time_ms REAL DEFAULT 80.0,
  confidence_score REAL DEFAULT 0.95,
  vdd_v REAL,
  fmax_ghz REAL,
  iddq_ma REAL,
  temp_c REAL DEFAULT 25.0,
  extended_params TEXT,
  tested_at TEXT
);

-- Remaining agent / KPI / telemetry tables are created by SQLAlchemy models.py.
-- See packages/verilumen_db/README.md for full list and seed instructions.
