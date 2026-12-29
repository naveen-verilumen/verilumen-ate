"""M9 configuration. Everything an operator may change is here or in an LBC_* environment variable."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENT_ID = "load_board_configurator"
HOST = "127.0.0.1"                                   # never 0.0.0.0
PORT = int(os.environ.get("LBC_PORT", "8010"))
DATA_DIR = os.environ.get("LBC_DATA_DIR", os.path.join(ROOT, "app", "data"))
DATASET_XLSX = os.path.join(DATA_DIR, "Tester_Dataset.xlsx")
BOARD_XLSX = os.path.join(DATA_DIR, "05_Board_Inputs.xlsx")
PAST_XLSX = os.path.join(DATA_DIR, "06_Past_Boards.xlsx")
CATALOG_XLSX = os.path.join(DATA_DIR, "card_catalog_v1.xlsx")      # M1: versioned card-spec catalog

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = (".xlsx", ".csv")            # strict mode; app/ingest accepts more
SAMPLES_DIR = os.path.join(ROOT, "app", "data", "samples")
MAX_PINS = 5000
MAX_SITES = 32
MAX_RUNS_KEPT = 20
MAX_JOBS_KEPT = 100
ADVISOR_WORKERS = 2

# Dashboard origins + local suite / Vite dev server origins.
ALLOWED_ORIGINS = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:5180",
    "http://localhost:5180",
    "http://127.0.0.1:8010",
    "http://localhost:8010",
]
CSP = "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000"

CARD_FIELDS = ("Slots_per_Card", "Channels_per_Card", "Max_Rate_Mbps", "Ch_Max_Current_A", "Ch_Max_Voltage_V", "Max_IO_V",
               "IO_V_Min", "Gang_Max_Channels")
INT_FIELDS = ("Slots_per_Card", "Channels_per_Card", "Gang_Max_Channels")
FRONTEND_DIST = os.path.join(ROOT, "frontend", "dist")

DATA_CATEGORIES = {
    "A": "source-verified (recovered from the Brief / board inputs)",
    "B": "engineering assumption - NOT a V93000 specification",
    "C": "synthetic / invented test data",
}
