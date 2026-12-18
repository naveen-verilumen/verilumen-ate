"""M9 service layer: the only module that talks to the engine and the advisor.

ADAPTER POINTS (change here if your M2-M6 split differs from what I assumed):
  * `lc`  - the engine. I import the unchanged legacy copy (app/engine/lb_configurator_legacy.py, M0.3),
            which has the same function names as the split modules. Replace the import to use the split modules.
  * _advisor_task() - runs app.advisor.loadboard_advisor.advise() in a per-run temp folder (same idea as M6
            runner.run_advisor). It does not use M6's app/jobs.py because I did not have its code to hand.
"""
import functools, hashlib, io, math, os, shutil, tempfile

import numpy as np
import pandas as pd

from app import config
from app.runs import ENGINE_CACHE, JOBS, RUNS, UPLOADS, Bounded
import secrets

try:
    from app.engine import lb_configurator_legacy as lc
except ImportError:                                   # pragma: no cover
    import lb_configurator as lc


class ApiError(Exception):
    def __init__(self, status, msg):
        self.status, self.msg = status, msg


# ---------------------------------------------------------------- helpers
def jsonable(o):
    if isinstance(o, pd.DataFrame):
        return jsonable(o.astype(object).where(o.notna(), None).to_dict("records"))
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [jsonable(v) for v in o]
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if (math.isnan(o) or math.isinf(o)) else float(o)
    if o is pd.NA or o is pd.NaT:
        return None
    return o


@functools.lru_cache(maxsize=1)
def base():
    d = lc.load_dataset(config.DATASET_XLSX)
    board = pd.read_excel(config.BOARD_XLSX, sheet_name="Board")
    return dict(d, board=board)


def defaults():
    b = base()
    spec = b["spec"].reset_index()
    pkg = pd.read_excel(config.BOARD_XLSX, sheet_name="Package").iloc[:, :4]
    return jsonable(dict(
        agent=config.AGENT_ID, cards=spec, system=b["system"], board=b["board"].iloc[:, :4], package=pkg,
        installed_inventory=b["installed"], data_categories=config.DATA_CATEGORIES,
        card_override_fields=list(config.CARD_FIELDS), max_sites=config.MAX_SITES,
        note="Card capacities are engineering assumptions (category B), not V93000 specifications. Past-board history is synthetic."))


# ---------------------------------------------------------------- uploads
def parse_upload(filename, data):
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise ApiError(415, "Only .xlsx and .csv files are accepted")
    if not data:
        raise ApiError(400, "The file is empty")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise ApiError(413, f"File too large (limit {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB)")
    try:
        if ext == ".csv":
            pins, rails = pd.read_csv(io.BytesIO(data)), None
        else:
            x = pd.read_excel(io.BytesIO(data), sheet_name=None, engine="openpyxl")
            if not x:
                raise ValueError("no sheets")
            pins, rails = x.get("Pins", next(iter(x.values()))), x.get("Rails")
    except Exception:                                  # noqa: BLE001 - never echo parser text or paths
        raise ApiError(400, "Could not read the file as a valid .csv or .xlsx pin list")
    if len(pins) > config.MAX_PINS:
        raise ApiError(413, f"Too many pins (limit {config.MAX_PINS})")
    if rails is not None:
        need = {"Rail_Name", "Voltage_V", "Max_Current_A", "Ball_Count"}
        miss = sorted(need - set(rails.columns))
        if miss:
            raise ApiError(422, "Rails sheet is missing required column(s): " + ", ".join(miss))
    return pins, rails


def validate_upload(filename, data):
    pins, rails = parse_upload(filename, data)
    clean, issues = lc.analyse_pins(pins)
    pid = secrets.token_hex(8)
    UPLOADS.put(pid, dict(pins=pins, rails=rails))
    summary = lc.pin_summary(clean) if "Pin_Type" in clean.columns else None
    errors = sum(i["level"] == "ERROR" for i in issues)
    return jsonable(dict(pinlist_id=pid, source="live", summary=summary, issues=issues, errors=errors,
                         warnings=len(issues) - errors, can_analyze=errors == 0,
                         rails_source="live" if rails is not None else "demo"))


# ---------------------------------------------------------------- analysis
def _spec_with_overrides(spec, overrides):
    spec = spec.copy()
    for t, fields in (overrides or {}).items():
        if t not in spec.index:
            raise ApiError(422, f"Unknown card type in card_overrides: {t}")
        for f, v in fields.items():
            if f not in config.CARD_FIELDS:
                raise ApiError(422, f"Field not editable: {f}")
            if not math.isfinite(v) or v < 0 or v > 1e6:
                raise ApiError(422, f"Value out of range for {t}.{f}")
            if f in ("Slots_per_Card", "Channels_per_Card"):
                if v < 1 or v != int(v):
                    raise ApiError(422, f"{t}.{f} must be a whole number >= 1")
                v = int(v)
            spec[f] = spec[f].astype(float) if f not in ("Slots_per_Card", "Channels_per_Card") else spec[f]
            spec.loc[t, f] = v
    return spec


def _key(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update((p.to_csv() if isinstance(p, (pd.DataFrame, pd.Series)) else repr(p)).encode()); h.update(b"|")
    return h.hexdigest()


def run_analysis(req):
    b = base()
    if req.pinlist_id:
        up = UPLOADS.get(req.pinlist_id)
        if up is None:
            raise ApiError(404, "pinlist_id not found or expired - upload the pin list again")
        pins, rails, source = up["pins"], (up["rails"] if up["rails"] is not None else b["rails"]), "live"
    else:
        pins, rails, source = b["pins"], b["rails"], "demo"
    spec = _spec_with_overrides(b["spec"], req.card_overrides)
    installed = req.scenario == "installed"
    inv = None
    if installed:
        inv = dict(req.inventory) if req.inventory is not None else dict(b["installed"] or {})
        for t, n in inv.items():
            if t not in spec.index:
                raise ApiError(422, f"Unknown card type in inventory: {t}")
            if n < 0 or n > 64:
                raise ApiError(422, f"Inventory count out of range for {t} (0-64)")
    elif req.inventory is not None:
        raise ApiError(422, "inventory is only valid with scenario 'installed'")
    over = {}
    if req.total_slots is not None: over["total_slots"] = req.total_slots
    if req.utility_lines is not None: over["utility_total"] = req.utility_lines
    cfg = lc.cfg_from_system(b["system"], config.BOARD_XLSX, inventory=inv, **over)
    sc = "I" if installed else "B"
    key = _key(pins, rails, spec, sorted((inv or {}).items()), sorted(over.items()), sc, req.target_sites, req.device, source)
    run = ENGINE_CACHE.get(key)
    cached = run is not None
    if run is None:
        res = lc.analyse(pins, rails, spec, cfg, b["system"], req.target_sites, config.BOARD_XLSX, config.PAST_XLSX, None,
                         use_advisor=False, device=req.device, scenario=sc)
        run = dict(res=res, source=source, scenario=sc, key=key, rails=rails, spec=spec, job_id=None)
        ENGINE_CACHE.put(key, run)
    run_id = secrets.token_hex(8)
    run = dict(run, run_id=run_id)
    res = run["res"]
    if req.use_advisor and res["status"] != "INVALID_INPUT" and res.get("recommended", 0) >= 1:
        run["job_id"] = JOBS.submit(key, lambda: _advisor_task(res, run["rails"], run["spec"], b["system"], sc))
    RUNS.put(run_id, run)
    return _payload(run, cached)


def _advisor_task(res, rails, spec, system, scenario):
    from app.advisor import loadboard_advisor as adv
    tmp = tempfile.mkdtemp(prefix="lbc_")
    try:
        d, r = os.path.join(tmp, "dataset.xlsx"), os.path.join(tmp, "results.xlsx")
        pins = res["pins"]
        lc.write_dataset_workbook(d, pins.assign(Diff_Partner=pins.get("Diff_Partner")), rails, spec, system)
        lc.write_results_workbook(r, res["plan"])
        return jsonable(adv.advise(d, r, config.BOARD_XLSX, config.PAST_XLSX, os.path.join(tmp, "out"), scenario=scenario))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _payload(run, cached):
    res = run["res"]; pl = res.get("plan")
    out = dict(
        run_id=run["run_id"], source=run["source"], cached=cached, device=res["device"],
        scenario="installed" if run["scenario"] == "I" else "target", status=res["status"],
        target_sites=res["target_sites"], max_resource_sites=res.get("max_resource_sites"), max_sites=res.get("max_sites"),
        recommended=res.get("recommended"), socket_array_limit=res["handler_limit"], explanation=res["explanation"],
        issues=res["issues"], summary=res.get("summary"), util=res.get("util"), sweep=res.get("sweep"), power=res.get("power"),
        risks=res["risks"], violations=res.get("violations", []),
        cards=pl["cards"] if pl is not None else None, railmap=pl["railmap"] if pl is not None else None,
        socket=res["socket"][0] if res.get("socket") else None,
        advisor_job_id=run["job_id"], advisor_status=(JOBS.get(run["job_id"]) or {}).get("status") if run["job_id"] else None,
        data_note="Card capacities are engineering assumptions; past-board history is synthetic.")
    return jsonable(out)


def get_job(jid):
    j = JOBS.get(jid)
    if j is None:
        raise ApiError(404, "Job not found or expired")
    return jsonable(dict(job_id=jid, status=j["status"], cached=j["cached"], result=j["result"], error=j["error"]))


def get_run(run_id):
    r = RUNS.get(run_id)
    if r is None:
        raise ApiError(404, "Run not found or expired - run the analysis again")
    return r


def pinmap_page(run_id, site, card, page, page_size):
    r = get_run(run_id)
    pl = r["res"].get("plan")
    if pl is None:
        raise ApiError(409, "This run has no pin map (invalid input)")
    df = pl["pinmap"]
    if site: df = df[df.Site == site]
    if card: df = df[df.Card == card]
    total = len(df)
    rows = df.iloc[(page - 1) * page_size: page * page_size]
    return jsonable(dict(run_id=run_id, source=r["source"], total=total, page=page, page_size=page_size, rows=rows))


def build_report_file(run_id):
    r = get_run(run_id)
    res = dict(r["res"])
    if r.get("job_id"):
        j = JOBS.get(r["job_id"])
        if j and j["status"] == "done":
            res["advisor"] = j["result"]
            res["risks"] = lc.risk_list(res)
    fd, path = tempfile.mkstemp(suffix=".xlsx", prefix="lbc_report_"); os.close(fd)
    try:
        lc.build_report(dict(res, plan=None) if res["status"] == "INVALID_INPUT" else res, path)
    except Exception:
        os.remove(path); raise
    return path


def try_mount_spa(app):
    """Mount built Vite SPA (`frontend/dist`) onto FastAPI without shadowing /api routes."""
    if not os.path.isdir(config.FRONTEND_DIST):
        return False
    try:
        import sys
        from pathlib import Path

        packages_dir = Path(__file__).resolve().parents[3] / "packages"
        if packages_dir.is_dir() and str(packages_dir) not in sys.path:
            sys.path.insert(0, str(packages_dir))
        from verilumen_spa.mount import mount_spa

        return mount_spa(app, config.FRONTEND_DIST)
    except Exception as e:                              # noqa: BLE001
        print("SPA not mounted:", type(e).__name__, e)
        return False
