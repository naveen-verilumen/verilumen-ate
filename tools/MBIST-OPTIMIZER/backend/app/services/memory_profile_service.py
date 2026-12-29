"""Read-only, version-scoped access to published memory profile snapshots."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from types import MappingProxyType
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError
from referencing import Registry
from referencing.exceptions import Unresolvable


_PROFILE_STEMS = MappingProxyType({
    ("PMIC-7A-SYNTH-V1.2", "1.0.0-generated-v1.2"): "pmic_7a_synth_v1_2",
})
_SCHEMA_VERSION = "1.0.0"
_DRAFT = "https://json-schema.org/draft/2020-12/schema"
_AUDIT_CHECKS = {
    "architecture", "counts", "keys_and_references", "capacity_and_geometry",
    "timing", "power_budgets", "provenance", "source_hashes",
}


class MemoryProfileNotFound(LookupError):
    """Unregistered profile version or absent entity in that profile."""


class MemoryProfileUnavailable(ValueError):
    """A registered profile could not be loaded or validated."""


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _copy(value: Any) -> Any:
    """Return a JSON-ready copy without exposing any cached mutable state."""
    if isinstance(value, Mapping):
        return {key: _copy(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_copy(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class MemoryProfileService:
    _memories: Mapping
    _controllers: Mapping
    _by_controller: Mapping[str, tuple[str, ...]]
    _by_type: Mapping[str, tuple[str, ...]]
    _timing: Mapping
    _power: Mapping
    _algorithms: Mapping
    _summary: Mapping

    @classmethod
    def load(cls, reports_dir: Path, architecture_version: str, dataset_version: str) -> "MemoryProfileService":
        stem = _PROFILE_STEMS.get((architecture_version, dataset_version))
        if stem is None:
            raise MemoryProfileNotFound("Memory profile version not found.")
        directory = reports_dir / "memory_profiling"
        try:
            return _load_snapshot(
                architecture_version, dataset_version,
                (directory / "memory_profile.schema.json").read_bytes(),
                (directory / f"{stem}.memory_profile.json").read_bytes(),
                (directory / f"{stem}.validation.json").read_bytes(),
            )
        except MemoryProfileUnavailable:
            raise
        except (OSError, ValueError, TypeError, KeyError, RecursionError, SchemaError,
                ValidationError, Unresolvable) as exc:
            raise MemoryProfileUnavailable("Memory profile artifacts are missing or invalid.") from exc

    def get_memory(self, memory_id: str, *, include_catalog: bool = False) -> dict[str, Any]:
        if memory_id not in self._memories:
            raise MemoryProfileNotFound("Memory not found in this profile.")
        memory = self._memories[memory_id]
        controller = self._controllers.get(memory["controller_id"]["value"])
        timing = self._timing.get(memory_id, ())
        detail = {
            "memory": memory,
            "controller": controller,
            "timing": timing,
            "power_profiles": self._power.get(memory_id, ()),
        }
        if include_catalog:
            algorithm_ids = {row["algorithm_id"]["value"] for row in timing}
            if controller is not None:
                for field in ("supported_algorithm_ids", "provisional_algorithm_ids"):
                    algorithm_ids.update(controller[field]["value"] or ())
            detail["architecture"] = self._summary["architecture"]
            detail["algorithms"] = {key: self._algorithms[key] for key in sorted(algorithm_ids)}
        return _copy(detail)

    def list_memories(
        self, *, controller_id: str | None = None, memory_type: str | None = None,
    ) -> list[dict[str, Any]]:
        ids = self._memories.keys() if controller_id is None else self._by_controller.get(controller_id, ())
        if memory_type is not None:
            of_type = frozenset(self._by_type.get(memory_type, ()))
            ids = (memory_id for memory_id in ids if memory_id in of_type)
        return [_copy(self._memories[memory_id]) for memory_id in ids]

    def get_controller(self, controller_id: str) -> dict[str, Any]:
        if controller_id not in self._controllers:
            raise MemoryProfileNotFound("Controller not found in this profile.")
        return _copy({
            "controller": self._controllers[controller_id],
            "memory_ids": self._by_controller.get(controller_id, ()),
        })

    def get_summary(self) -> dict[str, Any]:
        return _copy(self._summary)


def _object(raw: bytes) -> dict:
    def unique_keys(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("Duplicate JSON key")
            value[key] = item
        return value

    def finite_number(token):
        number = float(token)
        if not math.isfinite(number):
            raise ValueError("Non-finite JSON number")
        return number

    value = json.loads(raw, object_pairs_hook=unique_keys, parse_float=finite_number,
                       parse_constant=finite_number)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise MemoryProfileUnavailable(message)


def _id(field: dict, *, optional: bool = False) -> str | None:
    value = field["value"]
    if optional and field["availability"] == "UNKNOWN" and value is None:
        return None
    _require(field["availability"] == "KNOWN" and isinstance(value, str) and bool(value)
             and value == value.strip(), "Invalid identifier in memory profile.")
    return value


def _fields(node, path=""):
    if isinstance(node, dict):
        if "availability" in node and "provenance" in node and "value" in node:
            yield path, node
        else:
            for key, item in node.items():
                escaped_key = key.replace("~", "~0").replace("/", "~1")
                yield from _fields(item, f"{path}/{escaped_key}")
    elif isinstance(node, list):
        for i, item in enumerate(node):
            yield from _fields(item, f"{path}/{i}")


def _validate_completeness(profile: dict, audit: dict, domain_count: int) -> dict:
    counts = {name: len(profile[name]) for name in
              ("memories", "controllers", "algorithms", "timing", "power_profiles", "power_budgets")}
    counts["power_domains"] = domain_count
    # This count is evidence from the publish-time audit, not a row set in the snapshot.
    reported_counts = audit["counts"]
    _require(isinstance(reported_counts, dict) and all(type(value) is int for value in reported_counts.values()),
             "Invalid profile audit counts.")
    baseline_count = reported_counts["baseline_simulation_rows_checked"]
    _require(type(baseline_count) is int and baseline_count >= 0, "Invalid profile audit counts.")
    counts["baseline_simulation_rows_checked"] = baseline_count
    _require(reported_counts == counts, "Memory profile counts do not match the audit.")

    availability, provenance, unknown_paths = Counter(), Counter(), defaultdict(list)
    source_hashes = audit["source_hashes"]
    _require(isinstance(source_hashes, dict), "Invalid profile audit source hashes.")
    for path, field in _fields(profile):
        availability[field["availability"]] += 1
        provenance[field["provenance"]] += 1
        _require(all(ref["path"] in source_hashes for ref in field["sources"]),
                 "Memory profile references a source missing from the audit.")
        if field["availability"] == "UNKNOWN":
            unknown_paths[field["reason"]].append(path)
    _require(not availability["CONFLICT"] and availability == audit["field_availability"]
             and provenance == audit["field_provenance"],
             "Memory profile completeness or provenance does not match the audit.")
    reported_unknowns = audit["unknown_fields"]
    _require(isinstance(reported_unknowns, dict)
             and all(isinstance(paths, list) and all(isinstance(path, str) for path in paths)
                     for paths in reported_unknowns.values())
             and {reason: sorted(paths) for reason, paths in unknown_paths.items()}
             == {reason: sorted(paths) for reason, paths in reported_unknowns.items()},
             "Memory profile unknown fields do not match the audit.")
    total = sum(availability.values())
    return {
        "counts": counts, "field_availability": dict(availability), "field_provenance": dict(provenance),
        "total_fields": total, "known_fraction": availability["KNOWN"] / total,
    }


@lru_cache(maxsize=4)
def _load_snapshot(arch: str, dataset: str, schema_raw: bytes, profile_raw: bytes,
                   audit_raw: bytes) -> MemoryProfileService:
    # Exact artifact bytes and versions are the cache key, so on-disk changes
    # cannot get a stale successful validation, even if timestamps are unchanged.
    schema, profile, audit = map(_object, (schema_raw, profile_raw, audit_raw))
    digest = hashlib.sha256(profile_raw).hexdigest()
    _require(audit.get("profile_sha256") == digest, "Memory profile SHA-256 does not match the audit.")
    _require(schema.get("$schema") == _DRAFT, "Unsupported memory profile schema draft.")
    Draft202012Validator.check_schema(schema)
    # Only the on-disk schema is trusted; a reference must not trigger network access.
    Draft202012Validator(schema, registry=Registry()).validate(profile)
    architecture = profile["architecture"]
    _require(profile["schema_version"] == _SCHEMA_VERSION
             and _id(architecture["architecture_version"]) == arch
             and _id(architecture["dataset_version"]) == dataset
             and audit.get("architecture_version") == arch,
             "Memory profile versions do not match the requested version.")
    checks = audit["checks"]
    _require(audit.get("status") == "PASS" and audit.get("conflicts") == [] and isinstance(checks, dict)
             and _AUDIT_CHECKS <= checks.keys()
             and all(isinstance(value, dict) and value.get("status") == "PASS" and value.get("issues") == []
                     for value in checks.values()),
             "Memory profile audit does not establish a validated snapshot.")

    memories = dict(sorted(profile["memories"].items()))
    controllers = profile["controllers"]
    algorithms = profile["algorithms"]
    for collection, name in ((memories, "memory_id"), (controllers, "controller_id"),
                             (algorithms, "algorithm_id")):
        for key, record in collection.items():
            _require(_id(record[name]) == key, "Memory profile index ID does not match its record.")
    for controller in controllers.values():
        supported = controller["supported_algorithm_ids"]["value"] or []
        provisional = controller["provisional_algorithm_ids"]["value"] or []
        _require(set(supported + provisional) <= algorithms.keys() and not set(supported) & set(provisional),
                 "Invalid controller algorithm references in memory profile.")

    budgets = profile["power_budgets"]
    domains = {_id(row["domain_id"]) for row in budgets
               if row["definition"] == "ARCHITECTURE" and row["scope"] == "DOMAIN"}
    budget_keys = set()
    global_scenarios = {(row["definition"], _id(row["scenario_id"]))
                        for row in budgets if row["scope"] == "GLOBAL"}
    for row in budgets:
        scope, definition = row["scope"], row["definition"]
        domain = _id(row["domain_id"]) if scope == "DOMAIN" else None
        scenario = _id(row["scenario_id"], optional=definition == "ARCHITECTURE" and scope == "DOMAIN")
        _require(domain is None or domain in domains, "Unknown power budget domain in memory profile.")
        _require(definition != "SCHEDULER" or (definition, scenario) in global_scenarios,
                 "Unknown power budget scenario in memory profile.")
        key = (scope, definition, scenario, domain, _id(row["parameter"]))
        _require(key not in budget_keys, "Duplicate power budget in memory profile.")
        budget_keys.add(key)

    by_controller, by_type, timing, power = (defaultdict(list) for _ in range(4))
    for memory_id, memory in memories.items():
        controller = _id(memory["controller_id"], optional=True)
        memory_type = _id(memory["memory_type"], optional=True)
        domain = _id(memory["power_domain_id"], optional=True)
        _require(controller is None or controller in controllers, "Unknown memory controller in memory profile.")
        _require(domain is None or domain in domains, "Unknown memory power domain in memory profile.")
        if controller is not None:
            by_controller[controller].append(memory_id)
        if memory_type is not None:
            by_type[memory_type].append(memory_id)

    timing_keys, power_keys = set(), set()
    for row in profile["timing"]:
        memory_id, algorithm, model = (_id(row["memory_id"]), _id(row["algorithm_id"]),
                                       _id(row["model_id"], optional=True))
        _require(memory_id in memories and algorithm in algorithms, "Unknown timing reference in memory profile.")
        key = memory_id, algorithm, model
        _require(key not in timing_keys, "Duplicate timing record in memory profile.")
        timing_keys.add(key)
        timing[memory_id].append(row)
    for row in profile["power_profiles"]:
        memory_id, mode = _id(row["memory_id"]), _id(row["test_mode"])
        domain = _id(row["power_domain_id"], optional=True)
        _require(memory_id in memories and (domain is None or domain in domains),
                 "Unknown power profile reference in memory profile.")
        catalog_domain = _id(memories[memory_id]["power_domain_id"], optional=True)
        _require(domain is None or catalog_domain is None or domain == catalog_domain,
                 "Power profile domain disagrees with the memory catalog.")
        key = memory_id, mode
        _require(key not in power_keys, "Duplicate power profile record in memory profile.")
        power_keys.add(key)
        power[memory_id].append(row)

    summary = {
        "schema_version": _SCHEMA_VERSION, "architecture_version": arch, "dataset_version": dataset,
        "architecture": architecture, "profile_sha256": digest, "validation_status": audit["status"],
        **_validate_completeness(profile, audit, len(domains)),
    }
    return MemoryProfileService(*map(_freeze, (
        memories, controllers, by_controller, by_type, timing, power, algorithms, summary,
    )))
