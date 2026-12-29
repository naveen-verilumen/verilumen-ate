"""Temporary demo bridge exposing the 12 TTO dashboard blocks and correlated agents to Copilot.

Controlled by VERILUMEN_TTO_DEMO_CONTEXT (default "1"). Remove this module or set
VERILUMEN_TTO_DEMO_CONTEXT=0 after the demo when only database-ledger comparisons should answer.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

_DEMO_FILE = Path(__file__).with_name("tto_demo.json")
_CACHE: Optional[List[Dict[str, Any]]] = None

ML_SCRUB_PATTERNS = (
    (re.compile(r"\bRANSAC\b", re.I), "adaptive boundary extraction"),
    (re.compile(r"\bLightGBM\b", re.I), "adaptive repair analytics"),
    (re.compile(r"\bXGBoost\b", re.I), "predictive retest analytics"),
    (re.compile(r"\bLSTM\b", re.I), "sequence optimization"),
    (re.compile(r"\bGRU\s*/\s*RLS\b", re.I), "adaptive temporal drift"),
    (re.compile(r"\bTreeSHAP\b|\bSHAP\b", re.I), "decision factor attribution"),
)


def _scrub_ml(text: str) -> str:
    out = text
    for pat, repl in ML_SCRUB_PATTERNS:
        out = pat.sub(repl, out)
    return out


def demo_context_enabled() -> bool:
    if os.environ.get("VERILUMEN_ENV") == "test":
        return os.environ.get("VERILUMEN_TTO_DEMO_CONTEXT", "0").strip() == "1"
    return os.environ.get("VERILUMEN_TTO_DEMO_CONTEXT", "1").strip().lower() not in ("0", "false", "off", "no")


def load_tto_blocks() -> List[Dict[str, Any]]:
    global _CACHE
    if _CACHE is None:
        if not _DEMO_FILE.is_file():
            _CACHE = []
        else:
            _CACHE = json.loads(_DEMO_FILE.read_text(encoding="utf-8"))
    return _CACHE


def is_tto_dashboard_query(query: str, block_id: Optional[str] = None) -> bool:
    if not demo_context_enabled():
        return False
    if block_id and re.fullmatch(r"(?i)(?:why|explain this|how much|what about this)[?. ]*", query):
        return True
    if re.search(
        r"\b(test time by block|tto dashboard|test blocks?|sub-?tests?|parameter inspector|cost recovery|"
        r"projected annual savings|p72439|pc-?118|ws1|mbist|scan atpg|fmax search|adc linearity|"
        r"vmin|vmax|fmax|b(?:0[1-9]|1[012])|func\s*@?vmin|func\s*@?vmax|dc parametric|iddq|trim\s*/?\s*fuse|leakage|pll lock|continuity|"
        r"this block|selected block|currently selected)\b",
        query,
        re.I,
    ):
        return True
    return False


def _format_block(block: Dict[str, Any], include_details: bool = False) -> Dict[str, Any]:
    base = int(block.get("baselineMs", 0))
    saved = int(block.get("nominalSavedMs", 0))
    rem = max(0, base - saved)
    item: Dict[str, Any] = {
        "id": block["id"],
        "label": block["label"],
        "flow_code": block["flowCode"],
        "baseline_ms": base,
        "saved_ms": saved,
        "remaining_ms": rem,
        "reduction_pct": round(100*saved/base, 2) if base else None,
        "status": block["status"],
        "candidate_action": block.get("candidateAction"),
        "primary_parameter": _scrub_ml(block.get("primaryParameter", "")),
        "definition": _scrub_ml(block.get("parameterDefinition", "")),
        "correlated_agents": [
            {"id": ag["id"], "name": ag["name"], "capability": _scrub_ml(ag["parameter"])}
            for ag in block.get("correlatedAgents", [])
        ],
    }
    if block["status"] == "fail":
        item["failures"] = dict(actual=block["lotFail"], expected=block["lotExpectedFail"], limit=block["lotFailLimit"])
    if include_details:
        item.update(
            {
                "lot_p72439": {
                    "tested": block.get("lotTested"),
                    "pass": block.get("lotPass"),
                    "fail": block.get("lotFail"),
                    "fail_rate": block.get("lotFailRate"),
                    "expected_fail": block.get("lotExpectedFail"),
                    "limit": block.get("lotFailLimit"),
                    "fails_by_site": block.get("failsBySite") or None,
                },
                "sub_tests_lot": block.get("subTestsLot", []),
                "sub_tests_config": block.get("subTestsConfig", []),
                "time_breakdown": block.get("timeBreakdown"),
                "setup_details": block.get("setupDetails"),
                "recommendation": {
                    k: _scrub_ml(str(v))
                    for k, v in (block.get("optimizerRecommendation") or {}).items()
                },
                "throughput_impact": {
                    k: _scrub_ml(str(v))
                    for k, v in (block.get("throughputImpact") or {}).items()
                },
            }
        )
    return item


def retrieve_tto_evidence(
    query: str,
    *,
    domains: Optional[List[str]] = None,
    block_id: Optional[str] = None,
    rate_usd_hr: float = 100,
    dies_per_yr: int = 5_000_000,
) -> Optional[Dict[str, Any]]:
    if not demo_context_enabled():
        return None
    blocks = load_tto_blocks()
    if not blocks:
        return None

    q = query.lower()
    explicit_matches = []
    block_aliases = {
        "mbist": ("mbist", "m-bist", "b06", "march c"),
        "scan_atpg": ("scan atpg", "atpg", "b05"),
        "fmax_search": ("fmax search", "fmax", "b12"),
        "adc_linearity": ("adc linearity", "adc", "inl", "dnl", "b10"),
        "func_vmin": ("func @vmin", "func vmin", "vmin", "b07", "0.85v"),
        "func_vmax": ("func @vmax", "func vmax", "vmax", "b08", "1.15v", "hot high"),
        "dc_parametric": ("dc parametric", "dc param", "b04"),
        "iddq": ("iddq", "b03"),
        "trim_fuse": ("trim", "fuse", "b11"),
        "leakage": ("leakage", "b02"),
        "pll_lock": ("pll lock", "pll", "b09"),
        "continuity": ("continuity", "b01", "pc-118", "pc118", "site 6", "vss diode"),
    }

    for b in blocks:
        aliases = block_aliases.get(b["id"], (b["label"].lower(), b["id"]))
        if any(re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", q) for a in aliases):
            explicit_matches.append(b)

    # Also match blocks correlated to queried specialist agents (e.g. Shmoo -> Fmax search, Func @Vmin, MBIST)
    domain_set = set(domains or [])
    if not explicit_matches and block_id and re.search(r"\b(this block|selected block|it)\b|^(?:why|explain this|how much)[?. ]*$", q):
        explicit_matches = [b for b in blocks if b["id"] == block_id]
    if domain_set and not explicit_matches and not re.search(r"\b(tto|dashboard|test time by block)\b", q):
        mapped_domains = {
            "yield_advisor" if d == "yield" else ("test_time" if d == "test_time" else d)
            for d in domain_set
        }
        for b in blocks:
            ag_ids = {("yield_advisor" if ag["id"] == "yield" else ag["id"]) for ag in b.get("correlatedAgents", [])}
            if ag_ids & mapped_domains and b not in explicit_matches:
                explicit_matches.append(b)

    baseline_total = sum(int(b["baselineMs"]) for b in blocks)
    saved_total = sum(int(b["nominalSavedMs"]) for b in blocks)
    net_total = baseline_total - saved_total
    annual_hours = round((saved_total / 3_600_000) * dies_per_yr, 1)
    annual_dollars = int(saved_total * dies_per_yr * rate_usd_hr / 3_600_000 + 0.5)

    detailed = explicit_matches[:3]
    continuity = next(b for b in blocks if b["id"] == "continuity")
    wants_subtests = bool(re.search(r"\b(sub-?tests?|subtests?|site|lot p72439|breakdown|details?|parameter|definition|margin|recommendation)\b", query, re.I))
    summary_rows = [_format_block(b, include_details=(b in detailed and wants_subtests)) for b in blocks]

    return {
        "dashboard_view": "Test time by block (Demo scenario, Lot P72439 · WS1)",
        "lot_summary": {
            "lot": "P72439",
            "probed_dies": 16000,
            "total_blocks": len(blocks),
            "blocks_pass": sum(1 for b in blocks if b["status"] == "pass"),
            "blocks_fail": sum(1 for b in blocks if b["status"] == "fail"),
            "blocks_not_run": sum(1 for b in blocks if b["status"] == "not_run"),
            "continuity": {k:continuity[k] for k in ("lotFail", "lotExpectedFail", "lotFailLimit")},
        },
        "timing_summary": {
            "baseline_ms_per_die": baseline_total,
            "saved_ms_per_die": saved_total,
            "net_ms_per_die": net_total,
            "reduction_pct": round((saved_total / baseline_total) * 100, 2) if baseline_total else 0.0,
            "ate_rate_usd_per_hr": rate_usd_hr,
            "volume_dies_per_yr": dies_per_yr,
            "projected_annual_hours_recovered": annual_hours,
            "projected_annual_savings_usd": annual_dollars,
        },
        "matched_blocks": [row for row in summary_rows if any(b["id"] == row["id"] for b in detailed)],
        "failed_blocks": [b["label"] for b in blocks if b["status"] == "fail"],
        "all_blocks_summary": [
            f"{b['label']} ({b['flowCode']}): baseline {b['baselineMs']} ms, saved {b['nominalSavedMs']} ms, remaining {max(0, b['baselineMs'] - b['nominalSavedMs'])} ms, status {b['status']}"
            for b in blocks if not detailed
        ],
    }


def dashboard_read(query, block_id=None, rate=100, volume=5_000_000):
    """Read back exact dashboard values without a model or database fallback."""
    if not is_tto_dashboard_query(query, block_id):
        return None
    evidence = retrieve_tto_evidence(query, block_id=block_id, rate_usd_hr=rate, dies_per_yr=volume)
    if not evidence:
        return None
    rows = evidence["matched_blocks"]
    timing = evidence["timing_summary"]
    lines = ["Demo · " + evidence["lot_summary"]["lot"]]
    mismatch = re.search(r"\b(vmin|vmax|vdd)\s*(?:is|at|=|:|of)?\s*(\d+(?:\.\d+)?)\s*([gmk]?hz)\b", query, re.I)
    if mismatch:
        lines.append(f"{mismatch[2]} {mismatch[3]} is a frequency. {mismatch[1]} is a voltage.")
        lines.extend(f"{b['label']} — {b['primary_parameter']}" for b in rows)
    elif re.search(r"\b(time|savings?|saved?|remaining|baseline|optimized|cost|hours?|duration|projection|ms|pruned|failed|failures?)\b", query, re.I) and not re.search(r"\b(why|explain|sub-?tests?)\b", query, re.I):
        lines.extend(f"{b['label']} — {b['baseline_ms']} ms baseline, {b['remaining_ms']} ms remaining, {b['saved_ms']} ms saved ({b['reduction_pct']}%)."
                     for b in rows)
        if not rows or re.search(r"\b(total|overall|by block|dashboard)\b", query, re.I):
            lines.append(f"Per die — {timing['baseline_ms_per_die']} ms baseline, {timing['net_ms_per_die']} ms remaining, {timing['saved_ms_per_die']} ms saved ({timing['reduction_pct']}%).")
        if not rows and re.search(r"\bby block\b", query, re.I):
            lines.extend(evidence["all_blocks_summary"])
        if re.search(r"\b(cost|annual|projected|hours?|recovery)\b", query, re.I):
            lines.append(f"At {rate:g} USD/hour and {volume:,} dies/year, projected recovery is {timing['projected_annual_hours_recovered']:,} hours/year or {timing['projected_annual_savings_usd']:,} USD/year.")
        if re.search(r"\bfail(?:ed|ures?|s)?\b", query, re.I):
            for b in load_tto_blocks():
                if b["id"] in {r["id"] for r in rows} or (not rows and b["status"] == "fail"):
                    lines.append(f"{b['label']} — {b['status']}, {b['lotFail']} failures, {b['lotExpectedFail']} expected, limit {b['lotFailLimit']}.")
    else:
        return None
    return "\n".join(lines)

def block_fields(blocks):
    """Render only the selected inspector records when generation times out."""
    lines = ["Demo dashboard · Direct records · Ollama timed out"]
    for b in blocks:
        lines.extend([b["label"] + " — " + b["primary_parameter"], b["definition"],
                      f"{b['baseline_ms']} ms baseline, {b['remaining_ms']} ms remaining, "
                      f"{b['saved_ms']} ms saved ({b['reduction_pct']}%)."])
        if b.get("failures"):
            failures = b["failures"]
            lines.append(f"{failures['actual']} failures, {failures['expected']} expected, limit {failures['limit']}.")
        if b["correlated_agents"]:
            lines.append(", ".join(a["name"] for a in b["correlated_agents"]))
    return "\n".join(lines)
