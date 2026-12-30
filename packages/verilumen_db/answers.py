"""Deterministic database results for numeric and ledger questions."""
import os
import re
from pathlib import Path
from .catalog import AGENTS
from .file_inspector import inspect_dataset
from .records import catalog_summary, runs_for
from .timing import summary

_HIDDEN_METRIC_MAP = {
    "lstm_ms": "optimized_ms",
    "lstm_peak_mb": "optimized_peak_mb",
    "lstm_cycles": "optimized_cycles",
    "ml_recommendation": "recommendation",
}


def _clean_metric_name(name: str) -> str:
    return _HIDDEN_METRIC_MAP.get(name, name)


def _tto_demo_block_question(q: str, block_id: str | None) -> bool:
    if os.environ.get("VERILUMEN_ENV") == "test":
        return False
    if os.environ.get("VERILUMEN_TTO_DEMO_CONTEXT", "1").strip().lower() in ("0", "false", "off", "no"):
        return False
    if block_id and re.search(r"\b(this|selected|dashboard|block)\b", q, re.I):
        return True
    return bool(
        re.search(
            r"\b(test time by block|tto dashboard|test blocks?|sub-?tests?|parameter inspector|"
            r"cost recovery|projected annual savings|p72439|pc-?118|ws1|mbist|scan atpg|"
            r"fmax search|adc linearity|func\s*@?vmin|func\s*@?vmax|dc parametric|iddq|"
            r"trim\s*/?\s*fuse|leakage|pll lock|continuity|this block|selected block)\b",
            q,
            re.I,
        )
    )


async def database_answer(q, domains, lot_id=None, wafer_id=None, comparison_id=None, block_id=None, dataset_id=None, file_data=None):
    agents = ["yield" if a == "yield_advisor" else a for a in domains]
    agents = [a for a in agents if a in AGENTS]

    def reply(tool, lines, data):
        return {
            "mode": "live" if data else "missing",
            "tools_called": [tool],
            "reply": "\n".join(lines),
            "engine_used": "Database",
            "inference_ms": None,
            "sources": [tool],
            "data": data,
        }

    filename = re.search(r"(?<![\w.-])([\w.-]+\.(?:csv|log|stil|wgl|xlsx|zip|parquet|json))\b", q, re.I)
    if dataset_id or filename:
        if wafer_id or lot_id:
            return reply("ate_catalog", ["File totals cannot be attributed to a specific lot or wafer."], None)
        inspected = await inspect_dataset(dataset_id=dataset_id, filename=filename[1] if filename else None)
        if not inspected:
            return reply("ate_catalog", ["No unique file matches this selection. Attach the intended version."], None)
        parsed = inspected["parsed"]
        numbers = {"bytes": inspected["size_bytes"]}
        numbers.update({k: v for k,v in parsed.items() if type(v) in (int, float)})
        for field in ("pass_fail_counts", "summary_counts", "signal_directions"):
            numbers.update(parsed.get(field, {}))
        if "rows_parsed" in parsed:
            numbers["rows"] = parsed["rows_parsed"]
        if "inspection" in parsed:
            return reply("ate_catalog", [parsed["inspection"]], None)
        if file_data is not None and re.search(r"\b(why|explain|recommend|diagnose|cause|interpret|insights?)\b", q, re.I):
            file_data.update(parsed)
            return None
        lines = [f"{inspected['source']} ({inspected['origin']})",
                 ", ".join(f"{key} = {value}" for key,value in numbers.items())]
        if parsed.get("top_failing_patterns"):
            lines.append("Failing patterns " + ", ".join(f"{k} = {v}" for k,v in parsed["top_failing_patterns"].items()))
        if parsed.get("interpretation"):
            lines.append(parsed["interpretation"])
        for name, stats in parsed.get("numeric_columns", {}).items():
            if name.lower() in q.lower() or re.search(r"\b(range|mean|average|summari[sz]e|analy[sz]e)\b", q, re.I):
                lines.append(f"{name} [{stats['min']}, {stats['max']}], mean {stats['mean']}")
        for key in ("columns", "patterns", "signals", "periods", "waveform_tables", "scan_chains", "timeplates"):
            if parsed.get(key):
                lines.append(key + " = " + ", ".join(parsed[key]))
        return reply("ate_catalog", lines, {"id": inspected["dataset_id"], "metrics": numbers, "parsed": parsed})

    if re.search(r"\b(datasets?|input files?|stored files?|inventory)\b", q, re.I) and re.search(
        r"how many|count|list|loaded|stored|available|inventory|preloaded", q, re.I
    ):
        if lot_id or wafer_id:
            return reply("ate_catalog", ["The dataset inventory is suite-wide. Specify an agent result for a wafer lookup."], None)
        rows = [r for r in await catalog_summary() if not agents or r["agent"] in agents]
        return reply(
            "ate_catalog",
            [
                f"{r['agent']} · {r['inputs']} distinct inputs, {r['outputs']} outputs, {r['runs']} saved results"
                for r in rows
            ],
            rows,
        )

    timing = re.search(r"\b(tto|test time|time sav(?:ed|ings?)|time did .*save|saved time|baseline_ms|optimized_ms)\b", q, re.I)
    if timing and not re.search(r"\b(how does|what is a|define|definition|how to)\b", q, re.I):
        if not (lot_id or wafer_id) and _tto_demo_block_question(q, block_id) and not comparison_id and not re.search(
            r"\b(latest|stored|actual|ledger|selected run|recorded runs?|measured|estimated|vector memory|vector compression|vector scan)\b",
            q,
            re.I,
        ):
            return None
        match = re.search(r"\brun\s+((?:test-|model-)[a-zA-Z0-9_.-]+)", q)
        kind = next((k for k in ("measured", "estimated", "demo") if re.search(r"\b" + k + r"\b", q, re.I)), None)
        run = match[1] if match else comparison_id
        vector = re.search(r"\b(vector memory|vector compression|vector scan)\b", q, re.I)
        requested = ["test_time"] if vector else [a for a in agents if a != "test_time"]
        report = await summary(
            run,
            lot_id=lot_id,
            wafer_id=wafer_id,
            kind=kind,
            agent=requested[0] if len(requested) == 1 else None,
        )
        data, total = report["selected"], report["totals"]
        if not total:
            return reply("ate_test_time", ["No paired tester times were stored for this selection."], None)
        rows = [r for r in report["blocks"] if not requested or r["agent"] in requested]
        lines = [f"{data['label']} · {data['kind']}"]
        if data.get("wafer_id"):
            lines.append(f"Lot {data.get('lot_id') or 'unspecified'}, wafer {data['wafer_id']}")
        if not requested or len(rows) == len(report["blocks"]):
            pct = f" ({total['saved_pct']}%)" if total["saved_pct"] is not None else ""
            unit = "pair" if total["slots"] == 1 else "pairs"
            lines.append(
                f"{total['baseline_ms']} ms baseline → {total['optimized_ms']} ms optimized. "
                f"Net saving {total['saved_ms']} ms{pct} across {total['slots']} timing {unit}."
            )
        for row in (rows[:25] if len(report["blocks"]) > 1 else []):
            lines.append(
                f"{row['agent']} · {row['block']} · {row['baseline_ms']} → "
                f"{row['optimized_ms']} ms · saved {row['saved_ms']} ms"
            )
        missing = set(requested) - {r["agent"] for r in rows}
        if len(rows) > 25:
            lines.append(f"Showing 25 of {len(rows)} blocks.")
        if missing:
            lines.append("No paired times for " + ", ".join(sorted(missing)))
        return reply(
            "ate_test_time",
            lines,
            {
                "selected": data,
                "totals": total if len(rows) == len(report["blocks"]) else None,
                "blocks": rows,
            }
            if rows
            else None,
        )

    if wafer_id and wafer_id.upper().startswith("WFR-") and set(agents) == {"yield"}:
        return None  # Prefer the selected wafer's stored bin counts for explicit hub wafer IDs.
    if agents and (lot_id or wafer_id or re.search(
        r"\b(latest|last|stored|actual|results?|inputs?|outputs?|current run|metrics?|how many|how much|"
        r"what (?:is|was) (?:the |our )?(?:current )?(?:fpy|yield|shmoo accuracy|retest savings)|"
        r"compare .*yield.*retest|compare latest)\b",
        q,
        re.I,
    )) and not re.search(r"\b(analy[sz]e|interpret|explain|why|how does|patterns?|findings)\b", q, re.I):
        results, lines = [], []
        for agent in agents:
            runs = await runs_for(agent, lot_id, wafer_id, limit=1)
            if not runs:
                lines.append(f"{agent} · no saved results for this selection")
                continue
            run = runs[0]
            fields = run["inputs"] if re.search(r"\binputs?\b", q, re.I) else run["outputs"]
            values = {k: v for k, v in fields.items() if type(v) in (int, float, bool)}
            lines.append(f"{agent} · {run['action']} · {run['origin']} · {run['id'][:10]} · {run['created_at']}")
            lines.append(f"Lot {run['lot_id'] or 'unspecified'}, wafer {run['wafer_id'] or 'unspecified'}")
            terms = set(re.findall(r"[a-z]{3,}", q.lower()))
            ordered = sorted(values, key=lambda k: -len(set(re.split("[._]", k.lower())) & terms))
            lines.append(
                ", ".join(f"{_clean_metric_name(k)} = {values[k]}" for k in ordered[:12])
                or "No numeric fields recorded."
            )
            results.append({"agent": agent, "origin":run["origin"], "lot_id":run["lot_id"], "wafer_id":run["wafer_id"], "run_id": run["id"], "values": values})
        if len(results) > 1 and (any(not r["lot_id"] or not r["wafer_id"] for r in results)
                or len({(r["lot_id"], r["wafer_id"], r["origin"]) for r in results}) != 1):
            lines.insert(0, "Independent runs. A shared lot, wafer and source cannot be verified.")
        return reply("ate_agent_results", lines, results)

    return None
