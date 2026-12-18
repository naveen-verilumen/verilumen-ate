"""Path setup only. The prototype modules import each other by bare name (lb_configurator -> loadboard_advisor),
so the engine and advisor folders go on sys.path. No prototype code is changed for this."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for sub in ("app/engine", "app/advisor"):
    p = os.path.join(ROOT, sub)
    if p not in sys.path:
        sys.path.insert(0, p)


# M1.1/M1.2 files (data_loader.py, schema_validator.py) were not part of the shared kit.
# Tests that need them are skipped at collection time until the files are added.
collect_ignore = []
if not os.path.exists(os.path.join(ROOT, "app", "engine", "data_loader.py")):
    collect_ignore += ["test_assumptions.py", "test_m1_done.py", "test_loader.py", "test_schema_validator.py"]
