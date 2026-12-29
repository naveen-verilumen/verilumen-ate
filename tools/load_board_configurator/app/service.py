"""M9 service layer: the only module that talks to the engine and the advisor.

ADAPTER POINTS (change here if your M2-M6 split differs from what I assumed):
  * `lc`  - the engine. I import the unchanged legacy copy (app/engine/lb_configurator_legacy.py, M0.3),
            which has the same function names as the split modules. Replace the import to use the split modules.
  * _advisor_task() - runs app.advisor.loadboard_advisor.advise() in a per-run temp folder (same idea as M6
            runner.run_advisor). It does not use M6's app/jobs.py because I did not have its code to hand.
"""
import functools, hashlib, io, json, math, os, shutil, tempfile

import numpy as np
import pandas as pd

from app import config
from app.catalog import DEFAULT_PROFILE, load_catalog, validate_catalog_bytes
from app.catalog.loader import Catalog, _tables
from app.engine import rules as card_rules, ganging as gang_rules
from app import ingest as ing
from app.runs import ENGINE_CACHE, JOBS, RUNS, UPLOADS, Bounded
import secrets

try:
    from app.engine import engine_api as lc
except ImportError:                                   # pragma: no cover
    import lb_configurator as lc


class ApiError(Exception):
    def __init__(self, status, msg, extra=None):
        self.status, self.msg, self.extra = status, msg, (extra or {})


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
def catalog():
    return load_catalog(config.CATALOG_XLSX)


@functools.lru_cache(maxsize=8)
def _base(profile):
    cat = catalog()
    if profile not in cat.profile_names():
        raise ApiError(422, f"Unknown catalog_profile: {profile}")
    d = lc.load_dataset(config.DATASET_XLSX)
    d["spec"] = cat.spec(profile)
    inv = cat.inventory(profile)
    if inv is not None:
        d["installed"] = inv
    board = pd.read_excel(config.BOARD_XLSX, sheet_name="Board")
    return dict(d, board=board)


def base(profile=DEFAULT_PROFILE):
    return _base(profile)


def defaults(profile=DEFAULT_PROFILE):
    b = base(profile)
    spec = b["spec"].reset_index()
    pkg = pd.read_excel(config.BOARD_XLSX, sheet_name="Package").iloc[:, :4]
    return jsonable(dict(
        agent=config.AGENT_ID, cards=spec, system=b["system"], board=b["board"].iloc[:, :4], package=pkg,
        installed_inventory=b["installed"], data_categories=config.DATA_CATEGORIES,
        card_override_fields=list(config.CARD_FIELDS), max_sites=config.MAX_SITES,
        catalog=dict(version=catalog().version, profile=profile, profiles=catalog().profile_names(), default_profile=catalog().default_profile),
        card_strategies=list(card_rules.CARD_STRATEGIES), gang_ranks=list(gang_rules.GANG_RANKS),
        note="Card capacities are engineering assumptions (category B), not V93000 specifications unless the catalog marks them A. Past-board history is synthetic."))


def get_catalog(profile=None):
    cat = catalog()
    profile = profile or cat.default_profile
    if profile not in cat.profile_names():
        raise ApiError(404, f"Unknown catalog profile: {profile}")
    return jsonable(cat.to_api(profile))


def validate_catalog(filename, data):
    """Check an edited catalog file. 422 names the sheet, row and field of every problem."""
    if os.path.splitext(filename or "")[1].lower() != ".xlsx":
        raise ApiError(415, "Only an .xlsx catalog file is accepted")
    if not data:
        raise ApiError(400, "The file is empty")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise ApiError(413, f"File too large (limit {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB)")
    problems = validate_catalog_bytes(data)
    if problems:
        if len(problems) == 1 and problems[0]["sheet"] is None:
            raise ApiError(400, problems[0]["message"])
        first = problems[0]
        raise ApiError(422, f"Catalog has {len(problems)} problem(s). First: sheet {first['sheet']}, row {first['row']}, field {first['field']}: {first['message']}",
                       dict(problems=problems[:200]))
    cat = Catalog(_tables(io.BytesIO(data)))
    return dict(valid=True, problems=[], catalog_version=cat.version, profiles=cat.profile_names(), cards=int(len(cat.cards)))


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


def _ingest(filename, data, mapping=None, sheet=None):
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise ApiError(413, f"File too large (limit {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB)")
    try:
        got = ing.ingest(filename, data, mapping=mapping, sheet=sheet)
    except ing.IngestError as e:
        raise ApiError(e.status, e.msg)
    if len(got["pins"]) > config.MAX_PINS:
        raise ApiError(413, f"Too many pins (limit {config.MAX_PINS})")
    return got


def _rails_source(pins, rails):
    """Built-in rails are only used silently when the pin names are exactly the built-in demo device's."""
    if rails is not None:
        return "live"
    demo = set(base()["pins"]["Pin_Name"].astype(str).str.strip())
    if "Pin_Name" in pins and set(pins["Pin_Name"].dropna().astype(str).str.strip()) == demo:
        return "demo"
    return "missing"


def _records(df):
    return jsonable(df) if df is not None else []


def _describe(pid, entry):
    """Check the stored pin list and build the response for the Pin-list page."""
    pins, rep = entry["pins"], entry["report"]
    if rep is not None and "Pin_Name" not in pins:                     # column mapping still needed
        clean, issues = pins, [dict(level="ERROR", pin="*", issue="Choose the pin-name column in the column mapping")]
    else:
        clean, issues = lc.analyse_pins(pins)
    ok_cols = "Pin_Type" in clean.columns and "Group_Port" in clean.columns and len(clean) > 0
    summary = lc.pin_summary(clean) if ok_cols else None
    errors = sum(i["level"] == "ERROR" for i in issues)
    warnings = len(issues) - errors
    preview = []
    if ok_cols:
        cols = [c for c in ("Pin_Name", "Pin_Type", "Group_Port", "Data_Rate_Mbps", "Voltage_V", "Diff_Partner") if c in clean.columns]
        preview = _records(clean[cols])
    needs = bool(rep and rep["needs_mapping"])
    return jsonable(dict(pinlist_id=pid, source="live", filename=entry["filename"], summary=summary, issues=issues[:500], errors=errors,
                         warnings=warnings, can_analyze=errors == 0 and not needs, rails_source=entry["rails_source"],
                         rails=_records(entry["rails"]) if entry["rails"] is not None else [], report=rep, preview=preview))


def validate_upload(filename, data, strict=False, mapping=None, sheet=None):
    filename = os.path.basename((filename or "").replace("\\", "/"))[:120]
    if strict:                                          # the behaviour before M7, kept unchanged
        pins, rails = parse_upload(filename, data)
        report, source = None, ("live" if rails is not None else "demo")
    else:
        got = _ingest(filename, data, mapping, sheet)
        pins, rails, report = got["pins"], got["rails"], got["report"]
        source = _rails_source(pins, rails)
    pid = secrets.token_hex(8)
    entry = dict(pins=pins, rails=rails, report=report, filename=filename, data=data, rails_source=source)
    UPLOADS.put(pid, entry)
    return _describe(pid, entry)


def _upload(pid):
    up = UPLOADS.get(pid)
    if up is None:
        raise ApiError(404, "pinlist_id not found or expired - upload the pin list again")
    return up


def remap_upload(pid, mapping, sheet):
    up = _upload(pid)
    got = _ingest(up["filename"], up["data"], mapping, sheet)
    up.update(pins=got["pins"], report=got["report"])
    if got["rails"] is not None:
        up.update(rails=got["rails"], rails_source="live")
    elif up["rails_source"] in ("live", "demo", "missing"):
        up.update(rails=None, rails_source=_rails_source(got["pins"], None))
    return _describe(pid, up)


def set_rails(pid, rails, use_demo):
    up = _upload(pid)
    if use_demo:
        up.update(rails=None, rails_source="demo-confirmed")
    else:
        try:
            up.update(rails=ing.pipeline.check_rails(rails or []), rails_source="user")
        except ing.IngestError as e:
            raise ApiError(e.status, e.msg)
    return _describe(pid, up)


# ---------------------------------------------------------------- built-in samples (M8)
def samples():
    with open(os.path.join(config.SAMPLES_DIR, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def load_sample(sample_id):
    s = next((x for x in samples() if x["id"] == sample_id), None)
    if s is None:
        raise ApiError(404, "No such sample")
    with open(os.path.join(config.SAMPLES_DIR, s["file"]), "rb") as f:
        data = f.read()
    return dict(validate_upload(s["file"], data), device=s["device"])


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
            if f in config.INT_FIELDS:
                if v < 1 or v != int(v):
                    raise ApiError(422, f"{t}.{f} must be a whole number >= 1")
                v = int(v)
            if f not in ("Slots_per_Card", "Channels_per_Card"):
                spec[f] = spec[f].astype(float)
            spec.loc[t, f] = v
    d = spec[spec.Resource_Class == "DIGITAL"]
    bad = d[d.IO_V_Min > d.Max_IO_V]
    if len(bad):
        raise ApiError(422, f"{bad.index[0]}: IO_V_Min must not exceed Max_IO_V")
    return spec


def _key(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update((p.to_csv() if isinstance(p, (pd.DataFrame, pd.Series)) else repr(p)).encode()); h.update(b"|")
    return h.hexdigest()


def run_analysis(req):
    b = base(req.catalog_profile)
    rails_source, report = "demo", None
    if req.pinlist_id:
        up = UPLOADS.get(req.pinlist_id)
        if up is None:
            raise ApiError(404, "pinlist_id not found or expired - upload the pin list again")
        if up["report"] and (up["report"]["needs_mapping"] or "Pin_Name" not in up["pins"]):
            raise ApiError(409, "Confirm the column mapping on the Pin-list page first")
        pins, source, report, rails_source = up["pins"], "live", up["report"], up["rails_source"]
        if rails_source == "missing":
            rails = b["rails"].iloc[0:0]                   # never borrow another device's rails
        else:
            rails = up["rails"] if up["rails"] is not None else b["rails"]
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
    over["card_strategy"], over["gang_rank"] = req.card_strategy, req.gang_rank
    cfg = lc.cfg_from_system(b["system"], config.BOARD_XLSX, inventory=inv, **over)
    sc = "I" if installed else "B"
    key = _key(pins, rails, spec, sorted((inv or {}).items()), sorted(over.items()), sc, req.target_sites, req.device, source, req.catalog_profile, req.strategy)
    no_rails = rails_source == "missing"
    run = ENGINE_CACHE.get(key)
    cached = run is not None
    if run is None:
        res = lc.analyse(pins, rails, spec, cfg, b["system"], req.target_sites, None if no_rails else config.BOARD_XLSX, config.PAST_XLSX, None,
                         use_advisor=False, device=req.device, scenario=sc, strategy=req.strategy)
        req_plan = res.get("requested_plan")
        if req_plan and "UNSUPPORTED rate/voltage" in req_plan["limiting"]:
            pm = req_plan["pinmap"]
            bad = pm[pm.Status.str.contains("UNSUPPORTED", na=False)].drop_duplicates("Pin_Name")
            res["explanation"] += (f" No card in the table can carry {len(bad)} pin(s) per site at their rate and voltage "
                                   f"(for example {', '.join(bad.Pin_Name.astype(str).head(3))}; fastest {bad.Data_Rate_Mbps.max():.0f} Mbps). Adding more cards of the same types will not help.")
        if no_rails and res["status"] != "INVALID_INPUT":
            res["explanation"] = ("POWER NOT CHECKED: no power rails were given, so power supply cards and their slots are not counted "
                                  "and site counts may be too high. " + res["explanation"])
            res["risks"] = [dict(Severity="High", Risk="Power rails not provided", Value="0 rails", Limit="rails for this device",
                                 Reason="Power supply channels, slots, socket current and package current were not checked.",
                                 Mitigation="Enter the rails on the Pin-list page and run again.")] + res["risks"]
        run = dict(res=res, source=source, scenario=sc, key=key, rails=rails, spec=spec, job_id=None, profile=req.catalog_profile,
                   card_strategy=req.card_strategy, gang_rank=req.gang_rank)
        ENGINE_CACHE.put(key, run)
    run_id = secrets.token_hex(8)
    run = dict(run, run_id=run_id, rails_source=rails_source, input_report=report)
    res = run["res"]
    run["job_id"] = None
    if req.use_advisor and not no_rails and res["status"] != "INVALID_INPUT" and res.get("recommended", 0) >= 1:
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
        run_id=run["run_id"], rails_source=run["rails_source"], source=run["source"], cached=cached, device=res["device"],
        scenario="installed" if run["scenario"] == "I" else "target", status=res["status"],
        target_sites=res["target_sites"], max_resource_sites=res.get("max_resource_sites"), max_sites=res.get("max_sites"),
        recommended=res.get("recommended"), socket_array_limit=res["handler_limit"], explanation=res["explanation"],
        issues=res["issues"], summary=res.get("summary"), util=res.get("util"), sweep=res.get("sweep"), power=res.get("power"),
        risks=res["risks"], violations=res.get("violations", []),
        cards=pl["cards"] if pl is not None else None, railmap=lc.railmap_explained(pl) if pl is not None else None,
        catalog_profile=run.get("profile", DEFAULT_PROFILE), catalog_version=catalog().version,
        card_strategy=run.get("card_strategy", "cheapest_first"), gang_rank=run.get("gang_rank", "legacy"),
        socket=res["socket"][0] if res.get("socket") else None,
        advisor_job_id=run["job_id"], advisor_status=(JOBS.get(run["job_id"]) or {}).get("status") if run["job_id"] else None,
        data_note="Card capacities are engineering assumptions; past-board history is synthetic.")
    out["strategy"] = res.get("strategy", "capacity_first")
    out["strategy_used"] = res.get("strategy_used", "capacity_first")
    out["strategy_note"] = res.get("strategy_note", "")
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
    df = lc.pinmap_explained(pl)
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
        _finish_report(path, r)
    except Exception:
        os.remove(path); raise
    return path


def _finish_report(path, run):
    """Add the Input_Mapping sheet, drop power sheets when rails are unknown, and keep uploaded text from acting as formulas."""
    from openpyxl import load_workbook
    wb = load_workbook(path)
    if run["rails_source"] == "missing":
        for n in ("Power_Allocation", "Power_Summary"):
            if n in wb.sheetnames:
                del wb[n]
    rep = run["input_report"]
    ws = wb.create_sheet("Input_Mapping")
    ws.append(["Item", "Value"])
    ws.append(["Power rails", {"live": "from the uploaded file", "user": "entered by the user", "demo": "built-in demo rails (demo device)",
                               "demo-confirmed": "DEMO rails chosen by the user - NOT for this device",
                               "missing": "NOT PROVIDED - power was not checked"}[run["rails_source"]]])
    if rep:
        ws.append(["File format", rep["format"]]); ws.append(["Sheet", rep["sheet"]]); ws.append(["Header row", rep["header_row"]])
        for m in rep["mapping"]:
            ws.append([f"Column for {m['field']}", m["column"] or "(not found)"])
        for x in rep["inferred"]:
            ws.append(["Inferred", x])
        for x in rep["notes"]:
            ws.append(["Note", x])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 28, 110
    for sheet in wb:
        for row in sheet.iter_rows():
            for c in row:
                if c.data_type == "f":
                    c.data_type = "s"
    wb.save(path)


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
