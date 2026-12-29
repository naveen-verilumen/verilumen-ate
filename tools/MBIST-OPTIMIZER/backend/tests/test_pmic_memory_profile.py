"""Rebuild and verify only the PMIC profiling snapshots (no app imports or writes).

From the repository root, run:
    python backend/tests/test_pmic_memory_profile.py --write
Then run pytest on this file to verify the committed bytes against the inputs.
"""

import argparse
import ast
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "memory_profiling"
DATA = "data/PMIC Dataset/"
MANIFEST = DATA + "manifest.json"
CONFIG = DATA + "config/pmic_memory_architecture.json"
SPEC = DATA + "architecture/memory_architecture_specification.md"
ENGINE = "backend/app/techniques/scheduling/pmic_engine.py"
MEM, CTRL, MARCH, TESTS, POWER = (
    DATA + "generated/" + name + ".csv"
    for name in ("memory_catalog", "controller_map", "march_catalog", "memory_test_results", "power_profiles")
)
PROFILE_FILE = "pmic_7a_synth_v1_2.memory_profile.json"
VALIDATION_FILE = "pmic_7a_synth_v1_2.validation.json"
SYNTH, ENG = "SYNTHETIC", "ENGINEERING_SPECIFIED"


def source(path, locator, unit=None):
    return {"path": path, "locator": locator, "source_unit": unit}


def observation(value, path, locator, unit=None):
    return value, source(path, locator, unit)


def unknown(reason, unit=None, sources=()):
    return dict(value=None, unit=unit, availability="UNKNOWN", provenance="UNKNOWN",
                sources=list(sources), reason=reason)


def field(conflicts, key, *observations, unit=None, provenance=SYNTH, missing_reason=None):
    sources = []
    for _, ref in observations:
        if ref not in sources:
            sources.append(ref)
    if not observations or all(value is None for value, _ in observations):
        return unknown(missing_reason or "No value is recorded in the source.", unit, sources)
    first = observations[0][0]
    if any(value != first for value, _ in observations):
        conflicts.append({"field": key, "unit": unit, "observations": [
            {"value": value, "source": ref} for value, ref in observations
        ]})
        return {**unknown("Source values disagree; see the validation report.", unit, sources),
                "availability": "CONFLICT"}
    return dict(value=first, unit=unit, availability="KNOWN", provenance=provenance,
                sources=sources, reason=None)


def index(rows, columns, path):
    indexed = {}
    for row in rows:
        key = tuple(row[column] for column in columns)
        if any(not isinstance(value, str) or not value.strip() for value in key):
            raise ValueError(f"{path}: missing key {columns}: {key!r}")
        if key in indexed:
            raise ValueError(f"{path}: duplicate key {columns}: {key!r}")
        indexed[key] = row
    return indexed


def csv_observation(row, path, selector, column, convert=str, unit=None):
    raw = row.get(column)
    return observation(convert(raw) if raw not in (None, "") else None, path,
                       f"{selector}; column={column}", unit)


def scenario_definitions(code):
    """Read declared literal parameters without importing or calling the scheduler."""
    declarations = [node for node in ast.parse(code).body
                    if isinstance(node, ast.AnnAssign)
                    and isinstance(node.target, ast.Name) and node.target.id == "PMIC_SCENARIOS"]
    definition, = declarations
    seen = set()
    for key, call in zip(definition.value.keys, definition.value.values, strict=True):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id != "PMICScenarioConfig":
            raise ValueError("Expected literal PMICScenarioConfig declarations")
        sid = ast.literal_eval(key)
        if not isinstance(sid, str) or not sid.strip() or sid in seen:
            raise ValueError(f"{ENGINE}: blank or duplicate scenario key: {sid!r}")
        seen.add(sid)
        yield sid, {item.arg: ast.literal_eval(item.value) for item in call.keywords}


def render_json(document):
    return (json.dumps(document, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def build():
    paths = (MANIFEST, CONFIG, SPEC, ENGINE, MEM, CTRL, MARCH, TESTS, POWER)
    raw = {path: (ROOT / path).read_bytes() for path in paths}
    text = {path: data.decode("utf-8-sig") for path, data in raw.items()}
    manifest, config = json.loads(text[MANIFEST]), json.loads(text[CONFIG])

    def rows(path):
        return csv.DictReader(io.StringIO(text[path], newline=""))

    source_hashes = {}
    for path, data in raw.items():
        declared = next((item["sha256"] for item in manifest["generated_tables"].values()
                         if DATA + item["relative_path"] == path), None)
        actual = hashlib.sha256(data).hexdigest()
        source_hashes[path] = {
            "actual_sha256": actual, "manifest_sha256": declared,
            "status": "RECORDED" if declared is None else "MATCH" if declared == actual else "MISMATCH",
        }
    conflicts, failures = [], defaultdict(list)

    def check(rule, condition, detail):
        if not condition:
            failures[rule].append(detail)

    def make(key, *items, **kwargs):
        return field(conflicts, key, *items, **kwargs)

    def jo(value, pointer, unit=None):
        return observation(value, CONFIG, pointer, unit)

    profile = {"schema_version": "1.0.0", "architecture": {
        "architecture_version": make("architecture.architecture_version",
                                     jo(config["architecture_version"], "/architecture_version"),
                                     observation(manifest["architecture_specification"]["version"],
                                                 MANIFEST, "/architecture_specification/version")),
        "dataset_version": make("architecture.dataset_version",
                                observation(manifest["dataset_version"], MANIFEST, "/dataset_version")),
        "chip_family": make("architecture.chip_family", jo(config["chip_family"], "/chip_family")),
        "model_qualification": make("architecture.model_qualification",
                                    jo(config["qualification_taxonomy"]["dimension_4_physical_silicon_qualification"][0],
                                       "/qualification_taxonomy/dimension_4_physical_silicon_qualification/0"),
                                    observation(manifest["qualification_taxonomy"]["dimension_4_physical_silicon_qualification"][0],
                                                MANIFEST, "/qualification_taxonomy/dimension_4_physical_silicon_qualification/0")),
        "hardware_qualification": unknown("No hardware qualification evidence in the PMIC model.",
                                          sources=[source(MANIFEST, "/provenance_disclosure")]),
        "irdrop_zone_limits": unknown("The architecture defines power-domain caps, but no IR-drop zone caps.", "mW",
                                     [source(CONFIG, "/power_architecture")]),
    }, "memories": {}, "controllers": {}, "algorithms": {}, "timing": [], "power_profiles": [], "power_budgets": []}
    check("architecture", profile["architecture"]["architecture_version"]["value"] == "PMIC-7A-SYNTH-V1.2",
          "Unexpected or conflicting architecture version")

    memory_rows = index(rows(MEM), ("memory_id",), MEM)
    controller_rows = index(rows(CTRL), ("memory_id",), CTRL)
    march_rows = index(rows(MARCH), ("algorithm_id",), MARCH)
    power_rows = index(rows(POWER), ("memory_id", "test_mode"), POWER)
    config_mem = index(config["memory_inventory"], ("memory_id",), CONFIG)
    config_ctrl = index(config["controllers"], ("controller_id",), CONFIG)
    archdomains = config["power_architecture"]["power_domains"]
    domains = index(archdomains, ("domain_id",), CONFIG)
    domain_positions = {row["domain_id"]: i for i, row in enumerate(archdomains)}
    mem_positions = {row["memory_id"]: i for i, row in enumerate(config["memory_inventory"])}
    ctrl_positions = {row["controller_id"]: i for i, row in enumerate(config["controllers"])}
    members = defaultdict(list)
    for (mid,), row in sorted(controller_rows.items()):
        members[row["controller_id"]].append((mid, row))
    for label, valid in (
        ("memory JSON/CSV IDs", memory_rows.keys() == config_mem.keys()),
        ("memory/controller-map IDs", memory_rows.keys() == controller_rows.keys()),
        ("memory/power profile IDs", memory_rows.keys() == {(mid,) for mid, _ in power_rows}),
        ("controller IDs", config_ctrl.keys() == {(cid,) for cid in members}),
    ):
        check("keys_and_references", valid, label)

    march_fields = {
        "algorithm_id": "algorithm_id", "name": "algorithm_name", "sequence": "algorithm_sequence",
        "ops_per_address": "ops_per_address", "catalog_qualification": "qualification_status",
        "timing_eligibility": "timing_model_eligibility", "simulator_support": "simulator_support",
    }
    algorithm_ids = {}
    for (aid,), row in sorted(march_rows.items()):
        name = row["algorithm_name"]
        if not name or name in algorithm_ids:
            raise ValueError(f"{MARCH}: missing or duplicate algorithm name: {name!r}")
        algorithm_ids[name] = aid
        profile["algorithms"][aid] = {
            key: make(f"algorithms.{aid}.{key}",
                      csv_observation(row, MARCH, f"algorithm_id={aid}", column,
                                      int if key == "ops_per_address" else str,
                                      "operation/address" if key == "ops_per_address" else None),
                      unit="operation/address" if key == "ops_per_address" else None)
            for key, column in march_fields.items()
        }

    def resolve_algorithms(names, locator):
        for name in names:
            check("keys_and_references", name in algorithm_ids, f"{locator}: unknown algorithm {name}")
        # Preserve unresolved identifiers as evidence rather than dropping them.
        return sorted(algorithm_ids.get(name, name) for name in names)

    for (cid,), row in sorted(config_ctrl.items()):
        prefix = f"/controllers/{ctrl_positions[cid]}"
        known_members = members[cid]
        fields = {}
        for key, csv_col, value, convert, unit, provenance in (
            ("controller_id", "controller_id", cid, str, None, SYNTH),
            ("concurrency_limit", "controller_concurrency_limit", row["concurrency_limit"], int, "memory", ENG),
            ("bira_supported", "bira_supported", row["bira_supported"], lambda v: {"0": False, "1": True}[v], None, SYNTH),
            ("supported_algorithm_ids", "supported_algorithms",
             resolve_algorithms(row["supported_algorithms"], prefix),
             lambda v: resolve_algorithms(v.split(", "), prefix), None, ENG),
        ):
            json_col = "supported_algorithms" if key == "supported_algorithm_ids" else key
            items = [jo(value, f"{prefix}/{json_col}", unit)]
            items.extend(csv_observation(mapped, CTRL, f"memory_id={mid}", csv_col, convert, unit)
                         for mid, mapped in known_members)
            if key == "supported_algorithm_ids":
                items.extend((value, source(MARCH, f"algorithm_id={aid}; columns=algorithm_name,algorithm_id"))
                             for aid in value if (aid,) in march_rows)
            fields[key] = make(f"controllers.{cid}.{key}", *items, unit=unit, provenance=provenance)
        key = "provisional_algorithm_ids"
        value = resolve_algorithms(row["provisional_unqualified_algorithms"], prefix)
        fields[key] = make(f"controllers.{cid}.{key}", jo(value, prefix + "/provisional_unqualified_algorithms"),
                           *((value, source(MARCH, f"algorithm_id={aid}; columns=algorithm_name,algorithm_id"))
                             for aid in value if (aid,) in march_rows), provenance=ENG)
        profile["controllers"][cid] = fields

    memory_fields = {
        "memory_id": ("memory_id", str, None), "memory_type": ("memory_type", str, None),
        "bitcell": ("bitcell", str, None), "words": ("words", int, "word"),
        "word_width": ("word_width", int, "bit/word"), "capacity_bits": ("capacity_bits", int, "bit"),
        "functional_ports": ("ports", int, "port"), "test_ports": ("test_ports", int, "port"),
        "test_clock": ("test_clock_mhz", float, "MHz"), "controller_id": ("controller_id", str, None),
        "power_domain_id": ("power_domain_id", str, None), "irdrop_zone": ("irdrop_zone", str, None),
    }
    named_banks = {f"MEM_SRAM_B{i}" for i in range(8)}
    bank_locator = "section 2, inventory table: Core SRAM Lower and Core SRAM Upper"
    bank_range_documented = all(fragment in text[SPEC] for fragment in ("`MEM_SRAM_B0`–`B3`", "`MEM_SRAM_B4`–`B7`"))
    check("architecture", bank_range_documented, "Core SRAM bank references changed or disappeared")
    for (mid,), row in sorted(memory_rows.items()):
        selector = f"memory_id={mid}"
        prefix = f"/memory_inventory/{mem_positions[mid]}" if mid in mem_positions else None
        fields = {}
        for key, (col, convert, unit) in memory_fields.items():
            obs = [csv_observation(row, MEM, selector, col, convert, unit)]
            if prefix:
                obs.append(jo(config_mem[mid,].get(col), f"{prefix}/{col}", unit))
            if key == "controller_id" and (mid,) in controller_rows:
                obs.append(csv_observation(controller_rows[mid,], CTRL, selector, col))
            fields[key] = make(f"memories.{mid}.{key}", *obs, unit=unit)
        fields["named_bank_instance"] = (
            make(f"memories.{mid}.named_bank_instance", observation(mid, SPEC, bank_locator),
                 csv_observation(row, MEM, selector, "memory_id"))
            if bank_range_documented and mid in named_banks else
            unknown("No named bank instance for this memory in the architecture inventory table.",
                    sources=[source(SPEC, bank_locator)])
        )
        for key, unit in (("physical_parent_bank_id", None), ("sub_bank_count", "bank"), ("sub_bank_address_map", None)):
            fields[key] = unknown("The modeled inventory has no physical parent-bank or sub-bank topology.",
                                  unit, [source(CONFIG, prefix or "/memory_inventory")])
        fields["hardware_compatibility"] = unknown(
            "Controller catalog support does not establish per-memory hardware compatibility.",
            sources=[source(MANIFEST, "/qualification_taxonomy")])
        profile["memories"][mid] = fields
        for name in ("words", "word_width", "capacity_bits", "functional_ports", "test_ports", "test_clock"):
            val = fields[name]["value"]
            check("capacity_and_geometry", val is not None and val > 0, f"{mid}: invalid {name}")
        depth, width, cap, ports, test_ports = [fields[key]["value"] for key in
                                              ("words", "word_width", "capacity_bits", "functional_ports", "test_ports")]
        check("capacity_and_geometry", None not in (depth, width, cap) and depth * width == cap, mid)
        check("capacity_and_geometry", None not in (ports, test_ports) and test_ports <= ports, f"{mid}: test ports")
        check("keys_and_references", (fields["controller_id"]["value"],) in config_ctrl, f"{mid}: controller")
        check("keys_and_references", (fields["power_domain_id"]["value"],) in domains, f"{mid}: domain")

    baseline = index(rows(TESTS), ("die_id", "memory_id"), TESTS)
    baseline_fields = {
        "model_id": ("provenance", str, None), "test_clock": ("test_clock_mhz", float, "MHz"),
        "test_ports": ("test_ports_tested", int, "port"), "background_count": ("backgrounds", int, "background"),
        "total_cycles": ("total_cycles", int, "cycle"), "duration": ("execution_time_ms", Decimal, "ms"),
    }
    # One observation per distinct source value; record the first matching row key for audit.
    by_test = defaultdict(lambda: defaultdict(dict))
    die_counts = Counter()
    for (die, mid), row in sorted(baseline.items()):
        die_counts[die] += 1
        aid = row["algorithm_id"]
        check("keys_and_references", (mid,) in memory_rows and (aid,) in march_rows, f"{die}/{mid}: baseline reference")
        check("timing", aid == "MARCH_SS" and row["provenance"] == "NOMINAL_BASELINE_FAULT_FREE_SIMULATION"
              and row["pass_fail_status"] == "PASS_NOMINAL_MODEL", f"{die}/{mid}: baseline scope")
        check("timing", (aid,) in march_rows and row["ops_per_address"] == march_rows[aid,]["ops_per_address"],
              f"{die}/{mid}: operation count")
        for key, (col, convert, unit) in baseline_fields.items():
            val, ref = csv_observation(row, TESTS, f"die_id={die}; memory_id={mid}; algorithm_id={aid}", col, convert, unit)
            normal = float(val * 1000) if key == "duration" and val is not None else val
            by_test[mid, aid][key].setdefault(normal, ref)
    check("timing", all(count == len(memory_rows) for count in die_counts.values()),
          "Baseline simulation does not cover every catalog memory exactly once per die")

    for (mid,), mem in sorted(memory_rows.items()):
        selector = f"memory_id={mid}"
        for (aid,), algo in sorted(march_rows.items()):
            key_prefix = f"timing.{mid}.{aid}"
            record = {
                "memory_id": make(key_prefix + ".memory_id", csv_observation(mem, MEM, selector, "memory_id")),
                "algorithm_id": make(key_prefix + ".algorithm_id",
                                     csv_observation(algo, MARCH, f"algorithm_id={aid}", "algorithm_id")),
            }
            baseline_obs = by_test.get((mid, aid), {})
            us_fields = {"test_clock": "test_clock_mhz", "test_ports": "test_ports",
                         "total_cycles": "march_ss_cycles", "duration": "march_ss_time_us"}
            for key, (_, convert, original_unit) in baseline_fields.items():
                unit = "us" if key == "duration" else original_unit
                obs = list(baseline_obs.get(key, {}).items())
                if aid == "MARCH_SS" and key in us_fields:
                    obs.append(csv_observation(mem, MEM, selector, us_fields[key],
                                               float if key == "duration" else convert, unit))
                    if (mid,) in config_mem:
                        prefix = f"/memory_inventory/{mem_positions[mid]}"
                        if key == "duration":
                            for item, path, location in (
                                (mem["march_ss_time_ms"], MEM, selector + "; column=march_ss_time_ms"),
                                (config_mem[mid,]["march_ss_time_ms"], CONFIG, prefix + "/march_ss_time_ms"),
                            ):
                                obs.append(observation(float(Decimal(str(item)) * 1000), path, location, "ms"))
                        else:
                            obs.append(jo(config_mem[mid,].get(us_fields[key]), f"{prefix}/{us_fields[key]}", unit))
                record[key] = make(key_prefix + "." + key, *obs, unit=unit,
                                   missing_reason="No per-memory baseline is recorded for this algorithm.")
            if aid == "MARCH_SS":
                cycle, duration, ports, clock, backgrounds = (record[k]["value"] for k in
                    ("total_cycles", "duration", "test_ports", "test_clock", "background_count"))
                check("timing", bool(baseline_obs) and None not in (cycle, duration, ports, clock, backgrounds),
                      f"{mid}: missing March SS baseline fields")
                if None not in (cycle, duration, ports, clock, backgrounds) and clock > 0:
                    check("timing", backgrounds == 2 and cycle == int(algo["ops_per_address"]) * int(mem["words"]) * backgrounds * ports,
                          f"{mid}: cycle formula")
                    expected = Decimal(cycle) / Decimal(str(clock))
                    check("timing", abs(expected - Decimal(str(duration))) <= Decimal("0.005"), f"{mid}: duration in us")
            profile["timing"].append(record)

    for (mid, mode), row in sorted(power_rows.items()):
        key_prefix, selector = f"power_profiles.{mid}.{mode}", f"memory_id={mid}; test_mode={mode}"
        record = {}
        for key, col, convert, unit in (
            ("memory_id", "memory_id", str, None), ("test_mode", "test_mode", str, None),
            ("power_domain_id", "power_domain_id", str, None), ("irdrop_zone", "irdrop_zone", str, None),
            ("active_power", "active_power_mw", float, "mW"), ("leakage_power", "leakage_power_mw", float, "mW"),
            ("nominal_voltage", "voltage_nominal_v", float, "V"), ("peak_current", "peak_current_ma", float, "mA"),
            ("power_density", "power_density_mw_per_mm2", float, "mW/mm2"),
        ):
            obs = [csv_observation(row, POWER, selector, col, convert, unit)]
            if (mid,) in memory_rows and (key in ("memory_id", "power_domain_id", "irdrop_zone")
                                          or key == "active_power" and mode == "MARCH_SS_NOMINAL"):
                name = "modeled_test_power_mw" if key == "active_power" else col
                obs.append(csv_observation(memory_rows[mid,], MEM, f"memory_id={mid}", name, convert, unit))
                if (mid,) in config_mem:
                    obs.append(jo(config_mem[mid,].get(name), f"/memory_inventory/{mem_positions[mid]}/{name}", unit))
            if key == "nominal_voltage" and (row["power_domain_id"],) in domains:
                domain = row["power_domain_id"]
                obs.append(jo(domains[domain,]["nominal_voltage_v"],
                              f"/power_architecture/power_domains/{domain_positions[domain]}/nominal_voltage_v", unit))
            record[key] = make(key_prefix + "." + key, *obs, unit=unit)
        check("keys_and_references", (record["power_domain_id"]["value"],) in domains, f"{mid}/{mode}: power domain")
        profile["power_profiles"].append(record)

    def budget(definition, scope, scenario, domain, name, limit, ref):
        prefix = f"power_budgets.{definition}.{scenario}.{domain}.{name}"
        check("keys_and_references", domain is None or (domain,) in domains, f"{prefix}: domain")
        check("power_budgets", limit is not None and limit > 0, f"{prefix}: invalid limit")
        profile["power_budgets"].append({
            "definition": definition, "scope": scope,
            "scenario_id": make(prefix + ".scenario_id", (scenario, {**ref, "source_unit": None}),
                                missing_reason="Architecture domain limits have a source parameter but no scenario ID.",
                                provenance=ENG),
            "domain_id": None if scope == "GLOBAL" else make(prefix + ".domain_id",
                            (domain, {**ref, "source_unit": None}),
                            jo(domain, f"/power_architecture/power_domains/{domain_positions[domain]}/domain_id")
                            if domain in domain_positions else (domain, {**ref, "source_unit": None})),
            "parameter": make(prefix + ".parameter", (name, {**ref, "source_unit": None}), provenance=ENG),
            "limit": make(prefix + ".limit", (limit, ref), unit="mW", provenance=ENG),
        })

    arch_globals = config["power_architecture"]["global_caps_mw"]
    for sid, value in sorted(arch_globals.items()):
        budget("ARCHITECTURE", "GLOBAL", sid, None, "global_caps_mw", value,
               source(CONFIG, f"/power_architecture/global_caps_mw/{sid}", "mW"))
    for (domain,), row in sorted(domains.items()):
        for key in ("nominal_power_cap_mw", "throttled_sensitivity_cap_mw"):
            budget("ARCHITECTURE", "DOMAIN", None, domain, key, row.get(key),
                   source(CONFIG, f"/power_architecture/power_domains/{domain_positions[domain]}/{key}", "mW"))
    scenarios = dict(scenario_definitions(text[ENGINE]))
    for sid, row in sorted(scenarios.items()):
        check("keys_and_references", sid == row["scenario_id"], f"{sid}: scheduler key/ID mismatch")
        locator = f"PMIC_SCENARIOS[{sid!r}].global_power_cap_mw"
        budget("SCHEDULER", "GLOBAL", sid, None, "global_power_cap_mw", row["global_power_cap_mw"],
               source(ENGINE, locator, "mW"))
        if sid in arch_globals:
            make(f"power_budgets.shared_global.{sid}",
                 jo(arch_globals[sid], f"/power_architecture/global_caps_mw/{sid}", "mW"),
                 observation(row["global_power_cap_mw"], ENGINE, locator, "mW"), unit="mW", provenance=ENG)
        for domain, value in sorted(row["domain_power_caps_mw"].items()):
            budget("SCHEDULER", "DOMAIN", sid, domain, "domain_power_caps_mw", value,
                   source(ENGINE, f"PMIC_SCENARIOS[{sid!r}].domain_power_caps_mw[{domain!r}]", "mW"))
    check("keys_and_references", arch_globals.keys() <= scenarios.keys(), "Architecture global scenario IDs")

    expected = manifest["architecture_specification"]
    counts = {key: len(profile[key]) for key in
              ("memories", "controllers", "algorithms", "timing", "power_profiles", "power_budgets")}
    counts["power_domains"] = len(domains)
    counts["baseline_simulation_rows_checked"] = len(baseline)
    for observed, declared in (("memories", "memory_instance_count"), ("controllers", "controller_count"),
                               ("power_domains", "power_domain_count")):
        check("counts", counts[observed] == expected[declared], observed)
    for path, found in ((MEM, len(memory_rows)), (CTRL, len(controller_rows)), (MARCH, len(march_rows)),
                        (TESTS, len(baseline)), (POWER, len(power_rows))):
        check("counts", found == manifest["generated_tables"][Path(path).name]["row_count"], path)
    for path, entry in source_hashes.items():
        check("source_hashes", entry["status"] != "MISMATCH", path)

    def walk(item, path=""):
        if isinstance(item, dict) and "availability" in item:
            yield path, item
        elif isinstance(item, dict):
            for child, value in sorted(item.items()):
                yield from walk(value, f"{path}/{child.replace('~', '~0').replace('/', '~1')}")
        elif isinstance(item, list):
            for i, value in enumerate(item):
                yield from walk(value, f"{path}/{i}")

    fields = list(walk(profile))
    availability = Counter(value["availability"] for _, value in fields)
    provenance = Counter(value["provenance"] for _, value in fields)
    missing = defaultdict(list)
    for path, value in fields:
        if value["availability"] == "UNKNOWN":
            missing[value["reason"]].append(path)
    check("provenance", all(entry["path"] in raw for _, value in fields for entry in value["sources"]),
          "Profile refers to a source that was not hashed")
    check("provenance", not (provenance["HARDWARE_MEASURED"] or provenance["HARDWARE_VERIFIED"]),
          "The PMIC synthetic model cannot establish hardware evidence")
    validation = {
        "status": "PASS" if not failures and not conflicts else "DISCREPANCIES",
        "architecture_version": config["architecture_version"],
        "counts": counts, "field_availability": dict(availability), "field_provenance": dict(provenance),
        "unknown_fields": dict(missing), "conflicts": conflicts, "source_hashes": source_hashes,
        "checks": {rule: {"status": "FAIL" if rule in failures else "PASS", "issues": failures.get(rule, [])}
                   for rule in ("architecture", "counts", "keys_and_references", "capacity_and_geometry",
                                "timing", "power_budgets", "provenance", "source_hashes")},
        "profile_sha256": hashlib.sha256(render_json(profile)).hexdigest(),
    }
    return profile, validation


@pytest.fixture(scope="module")
def rebuilt():
    return build()


def test_pmic_profiling_snapshots_rebuild_byte_for_byte(rebuilt):
    profile, validation = rebuilt
    assert (OUT / PROFILE_FILE).read_bytes() == render_json(profile)
    assert (OUT / VALIDATION_FILE).read_bytes() == render_json(validation)
    assert validation["status"] == "PASS", (validation["checks"], validation["conflicts"])


def test_pmic_profile_keeps_missing_and_modeled_data_distinct(rebuilt):
    profile, validation = rebuilt
    assert len(profile["memories"]) == 24
    for memory in profile["memories"].values():
        for key in ("physical_parent_bank_id", "sub_bank_count", "sub_bank_address_map", "hardware_compatibility"):
            assert memory[key]["availability"] == "UNKNOWN" and memory[key]["value"] is None
    timings = profile["timing"]
    assert len({(row["memory_id"]["value"], row["algorithm_id"]["value"], row["model_id"]["value"])
                for row in timings}) == len(timings)
    assert sum(row["duration"]["availability"] == "KNOWN" for row in timings) == 24
    for row in timings:
        if row["algorithm_id"]["value"] != "MARCH_SS":
            assert row["duration"]["availability"] == "UNKNOWN"
    assert profile["algorithms"]["MARCH_LR"]["catalog_qualification"]["value"] == "PROVISIONAL_UNQUALIFIED"
    assert all(row["limit"]["provenance"] == ENG for row in profile["power_budgets"])
    assert all(row["active_power"]["provenance"] == SYNTH for row in profile["power_profiles"])
    assert not set(validation["field_provenance"]) & {"HARDWARE_MEASURED", "HARDWARE_VERIFIED"}


def test_pmic_profile_rejects_duplicate_ids_and_preserves_conflicting_evidence():
    with pytest.raises(ValueError, match="duplicate key"):
        index([{"memory_id": "A"}, {"memory_id": "A"}], ("memory_id",), MEM)
    conflicts = []
    result = field(conflicts, "example", observation(4, MEM, "example", "mW"),
                   observation(5, CONFIG, "/example", "mW"), unit="mW")
    assert result["value"] is None and result["availability"] == "CONFLICT"
    assert [item["value"] for item in conflicts[0]["observations"]] == [4, 5]
    assert len(result["sources"]) == 2


def test_pmic_profile_reports_hash_and_capacity_conflicts_without_editing_sources(monkeypatch):
    read_bytes = Path.read_bytes

    def conflicting_catalog(path):
        data = read_bytes(path)
        if path == ROOT / MEM:
            return data.replace(b",65536,", b",65535,", 1)
        return data

    monkeypatch.setattr(Path, "read_bytes", conflicting_catalog)
    profile, validation = build()
    assert validation["status"] == "DISCREPANCIES"
    assert validation["source_hashes"][MEM]["status"] == "MISMATCH"
    assert validation["checks"]["capacity_and_geometry"]["status"] == "FAIL"
    field_record = profile["memories"]["MEM_SRAM_B0"]["capacity_bits"]
    assert field_record["value"] is None and field_record["availability"] == "CONFLICT"
    (conflict,) = validation["conflicts"]
    assert conflict["field"] == "memories.MEM_SRAM_B0.capacity_bits"
    assert {observation["value"] for observation in conflict["observations"]} == {65535, 65536}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", required=True, help="Write only the two profiling snapshots.")
    parser.parse_args()
    profile, validation = build()
    (OUT / PROFILE_FILE).write_bytes(render_json(profile))
    (OUT / VALIDATION_FILE).write_bytes(render_json(validation))
    print(json.dumps({key: validation[key] for key in ("status", "counts", "field_availability", "field_provenance", "checks")}))
