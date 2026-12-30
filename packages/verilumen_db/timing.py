"""Only paired, non-overlapping serial measurements belong in the TTO ledger."""
import csv
import io
import re
from decimal import Decimal, InvalidOperation
from sqlalchemy import func, select

from .catalog import AGENTS, identity, insert_once
from .ledger_models import Comparison, Execution, RunFile, Timing
from .session import AsyncSessionLocal


def ns(value):
    try:
        d = Decimal(str(value))
        if not d.is_finite() or d < 0 or d > 86_400_000:
            raise ValueError
        nano = d * 1_000_000
        if nano != int(nano):
            raise ValueError
        return int(nano)
    except (ValueError, InvalidOperation, OverflowError):
        raise ValueError("Time must be 0 to 86400000 ms at nanosecond precision") from None


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}", value):
        raise ValueError("Expected a single identifier of up to 64 characters")
    return value


COLUMNS = ("run_id", "lot_id", "wafer_id", "unit_id", "attempt", "block", "agent",
           "baseline_ms", "optimized_ms", "kind")


def parse_timing(content):
    rows = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
    if sorted(rows.fieldnames or []) != sorted(COLUMNS):
        raise ValueError("Required timing columns: " + ", ".join(COLUMNS))
    scope = None
    slots = {}
    for n, row in enumerate(rows, 2):
        if n > 50001 or None in row or None in row.values():
            raise ValueError("Expected a complete run with at most 50000 rows")
        run, lot, wafer, unit, attempt, block, agent, base, opt, kind = [row[k].strip() for k in COLUMNS]
        if kind not in ("measured", "estimated", "demo") or agent not in AGENTS:
            raise ValueError(f"Unknown kind or agent at line {n}")
        current = identifier(run), identifier(lot), identifier(wafer), kind
        if current != (scope or current):
            raise ValueError("Use one run, lot, wafer and evidence kind per file")
        scope = current
        if not re.fullmatch(r"[1-9][0-9]{0,5}", attempt):
            raise ValueError(f"Invalid attempt at line {n}")
        key = identifier(unit), int(attempt), identifier(block).lower()
        if key in slots:
            raise ValueError(f"Duplicate serial slot at line {n}. Report the combined block once.")
        slots[key] = agent, ns(base), ns(opt)
    if not slots:
        raise ValueError("No timing pairs supplied")
    return scope, slots


async def commit_timing(db, parsed, dataset_id):
    (run, lot, wafer, kind), slots = parsed
    # A run ID is a stable tester execution ID, never an import or a file name.
    cid = "test-" + run
    added = await insert_once(db, Comparison, id=cid, lot_id=lot, wafer_id=wafer,
                              kind=kind, label=run)
    if not added:
        old = await db.get(Comparison, cid)
        pairs = await db.execute(select(Timing, Execution.agent).join(Execution).where(
            Timing.comparison_id == cid))
        existing = {(x.unit_id, x.attempt, x.block): (agent, x.baseline_ns, x.optimized_ns)
                    for x, agent in pairs}
        if (old.lot_id, old.wafer_id, old.kind) != (lot, wafer, kind) or existing != slots:
            raise ValueError("Existing run ID has different data. Original run preserved.")
        return cid, False
    ids = {}
    for agent in sorted({value[0] for value in slots.values()}):
        rid = ids[agent] = identity(cid, agent)
        events = [v for v in slots.values() if v[0] == agent]
        db.add(Execution(id=rid, agent=agent, action="serial_test", origin=kind,
                         lot_id=lot, wafer_id=wafer, inputs={"run_id": run},
                         outputs={"slots": len(events), "baseline_ms": sum(v[1] for v in events)/1e6,
                                  "optimized_ms": sum(v[2] for v in events)/1e6}))
    await db.flush()
    db.add_all(RunFile(run_id=rid, dataset_id=dataset_id, role="input") for rid in ids.values())
    await db.execute(Timing.__table__.insert(), [
        dict(comparison_id=cid, unit_id=unit, attempt=attempt, block=block,
             run_id=ids[agent], baseline_ns=base, optimized_ns=opt)
        for (unit, attempt, block), (agent, base, opt) in slots.items()])
    return cid, True


def retest_slots(raw):
    """Retest estimates are seconds per failure event, not seconds per first test."""
    records, impact = raw.get("records"), raw.get("cost_impact")
    if not isinstance(records, list) or not records or not isinstance(impact, dict):
        return {}
    slots = {}
    for event in records:
        unit = identifier(event["Wafer_ID"]) + "/" + identifier(event["Device_ID"])
        attempt = event["Failure_Event"]
        decision = event["AI_Recommendation"]
        if (type(attempt) is not int or attempt < 1 or len(unit) > 64 or (unit, attempt) in slots
                or decision not in ("RETEST", "DON'T RETEST")):
            return {}
        duration = Decimal(str(event["Estimated_Retest_Time_sec"]))
        if not duration.is_finite() or not 0 <= duration <= 86400:
            return {}
        base = int((duration * 1_000_000_000).to_integral_value())
        slots[unit, attempt] = (base, base if decision == "RETEST" else 0)
    if impact.get("total_events") != len(slots):
        return {}
    for i, field in enumerate(("total_retest_time_sec", "ai_recommended_retest_time_sec")):
        expected = Decimal(str(impact[field])) * 1_000_000_000
        if not expected.is_finite() or abs(sum(t[i] for t in slots.values())-expected) > len(slots):
            return {}
    return slots


async def model_pair(db, run_id, agent, outputs, origin, raw):
    try:
        if agent == "test_time":
            block = "vector_scan"
            slots = {("model", 1): (ns(outputs["full_ms"]), ns(outputs["lstm_ms"]))}
        elif agent in ("dc_parametric", "mbist_optimizer", "iddq_opt"):
            block = {"mbist_optimizer": "mbist", "iddq_opt": "iddq"}.get(agent, "dc_parametric")
            if raw.get("status") != "ok" or raw.get("block_id") != block:
                return
            base, opt = ns(raw["baseline_ms"]), ns(raw["optimized_ms"])
            # B04 rounds to 2 decimals, B06 to 5, B03 (IDDQ) to 1.
            tolerance = 5 if block == "mbist" else (100_000 if block == "iddq" else 5000)
            saved = Decimal(str(raw["saved_ms"])) * 1_000_000
            if not saved.is_finite() or abs(base - opt - saved) > tolerance:
                return
            if block == "mbist" or raw.get("is_synthetic") or raw.get("source") == "demo":
                origin = "demo"
            slots = {("model", 1): (base, opt)}
        elif agent == "ra_advisor":
            block = "repair"
            if "die_history" in raw:
                history = raw["die_history"]
                slots = {(str(row["die_index"]), 1): (ns(row["legacy_time_ms"]), ns(row["ai_time_ms"]))
                         for row in history}
                if len(slots) != len(history) or len(slots) != raw["session_summary"]["dies_processed"]:
                    return
            else:
                slots = {("model", 1): (ns(outputs["legacy_time_ms"]), ns(outputs["ai_time_ms"]))}
        elif agent == "retest":
            block = "retest_batch"
            slots = retest_slots(raw)
        else:
            return
    except (KeyError, ValueError, TypeError, InvalidOperation, OverflowError):
        # Keep the original agent output even when no timing pair can be proven.
        return
    if not slots:
        return
    kind = "demo" if origin == "demo" else "estimated"
    cid = "model-" + run_id
    run = await db.get(Execution, run_id)
    if await insert_once(db, Comparison, id=cid, kind=kind, lot_id=run.lot_id, wafer_id=run.wafer_id,
                         label=f"{block.replace('_', ' ').title()} · {run_id[:8]}"):
        await db.execute(Timing.__table__.insert(), [
            dict(comparison_id=cid, unit_id=unit, attempt=attempt, block=block,
                 run_id=run_id, baseline_ns=a, optimized_ns=b)
            for (unit, attempt), (a, b) in slots.items()])


def totals(a, b, n):
    return {"slots": n, "baseline_ms": a / 1e6, "optimized_ms": b / 1e6,
            "saved_ms": (a-b) / 1e6, "saved_pct": round(100*(a-b)/a, 4) if a else None}


def describe(c):
    return {"id": c.id, "kind": c.kind, "label": c.label, "lot_id": c.lot_id,
            "wafer_id": c.wafer_id, "created_at": c.created_at.isoformat()}


async def summary(comparison_id=None, *, lot_id=None, wafer_id=None, kind=None, agent=None):
    async with AsyncSessionLocal() as db:
        stmt = select(Comparison)
        wafer_slot = (Timing.block == "retest_batch") & (func.substr(Timing.unit_id, 1, len(wafer_id or "")+1) == (wafer_id or "")+"/")
        if wafer_id:
            stmt = stmt.where((Comparison.wafer_id == wafer_id) | (
                Comparison.wafer_id.is_(None) & Comparison.id.startswith("model-") &
                Comparison.id.in_(select(Timing.comparison_id).where(wafer_slot))))
        for col, value in ((Comparison.lot_id, lot_id),
                           (Comparison.kind, kind)):
            if value:
                stmt = stmt.where(col == value)
        if agent:
            stmt = stmt.where(Comparison.id.in_(select(Timing.comparison_id).join(Execution).where(
                Execution.agent == agent)))
        stmt = stmt.order_by((Comparison.kind == "measured").desc(), Comparison.created_at.desc(), Comparison.id)
        choices = list(await db.scalars(stmt.limit(100)))
        selected = (await db.scalar(stmt.where(Comparison.id == comparison_id)) if comparison_id
                    else next(iter(choices), None))
        if selected and selected not in choices:
            choices.append(selected)
        data = {"choices": [describe(x) for x in choices], "selected": None, "totals": None, "blocks": []}
        if not selected:
            return data
        subset = bool(wafer_id and selected.wafer_id is None)
        rows = (await db.execute(select(Execution.agent, Timing.block, func.sum(Timing.baseline_ns),
                                        func.sum(Timing.optimized_ns), func.count())
                .join(Execution, Timing.run_id == Execution.id).where(Timing.comparison_id == selected.id, wafer_slot if subset else True, Execution.agent == agent if agent else True)
                .group_by(Execution.agent, Timing.block).order_by(Execution.agent, Timing.block))).all()
        data["selected"] = describe(selected)
        if subset:
            data["selected"].update(wafer_id=wafer_id, subset=True)
        if rows:
            data["blocks"] = [dict(agent=agent, block=block, **totals(int(a), int(b), n))
                              for agent, block, a, b, n in rows]
            data["totals"] = totals(*(sum(int(r[i]) for r in rows) for i in (2, 3, 4)))
        return data
