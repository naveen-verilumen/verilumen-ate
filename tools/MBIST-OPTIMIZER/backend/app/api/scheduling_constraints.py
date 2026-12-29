from fastapi import APIRouter, Depends, HTTPException

from app.api.dataset import _bundle
from app.api.health import get_repository
from app.core.config import settings
from app.core.errors import ConstraintConfigError, DatasetLoadError
from app.data.loader import DatasetRepository
from app.schemas.scheduling_constraints import (
    ConstraintSheet,
    ControllerUpdate,
    PowerCapUpdate,
    ValidateRequest,
    ValidationResult,
    ZoneLimitUpdate,
)
from app.techniques.scheduling.constraints import (
    ConstraintStore,
    apply_power_cap,
    build_sheet,
    clear_zone_limit,
    set_zone_limit,
    validate_constraints,
)

router = APIRouter(prefix="/scheduling/constraints", tags=["scheduling-constraints"])


def get_constraint_store() -> ConstraintStore:
    return _store


_store = ConstraintStore(settings.constraints_path)


def _known_zones(repository: DatasetRepository) -> set[str]:
    try:
        bundle = repository.get()
    except DatasetLoadError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return set(bundle.memories["irdrop_zone"].astype(str))


def _sheet(store: ConstraintStore, repository: DatasetRepository, memory_ids: list[str] | None = None) -> ConstraintSheet:
    try:
        stored = store.load()
        bundle = repository.get()
    except ConstraintConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DatasetLoadError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return build_sheet(stored, bundle, store.path, memory_ids)


@router.get("", response_model=ConstraintSheet)
def read_constraints(
    store: ConstraintStore = Depends(get_constraint_store),
    repository: DatasetRepository = Depends(get_repository),
) -> ConstraintSheet:
    return _sheet(store, repository)


@router.put("/power-cap", response_model=ConstraintSheet)
def update_power_cap(
    body: PowerCapUpdate,
    store: ConstraintStore = Depends(get_constraint_store),
    repository: DatasetRepository = Depends(get_repository),
) -> ConstraintSheet:
    try:
        stored = apply_power_cap(store.load(), body.value_mw, body.use_experimental_scenario)
        store.save(stored)
    except ConstraintConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _sheet(store, repository)


@router.put("/controller", response_model=ConstraintSheet)
def update_controller(
    body: ControllerUpdate,
    store: ConstraintStore = Depends(get_constraint_store),
    repository: DatasetRepository = Depends(get_repository),
) -> ConstraintSheet:
    try:
        stored = store.load()
    except ConstraintConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    stored.controller_constraint_enabled = body.enabled
    store.save(stored)
    return _sheet(store, repository)


@router.put("/zones/{zone_id}", response_model=ConstraintSheet)
def update_zone_limit(
    zone_id: str,
    body: ZoneLimitUpdate,
    store: ConstraintStore = Depends(get_constraint_store),
    repository: DatasetRepository = Depends(get_repository),
) -> ConstraintSheet:
    try:
        stored = set_zone_limit(store.load(), zone_id, body.limit_mw, _known_zones(repository))
        store.save(stored)
    except ConstraintConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _sheet(store, repository)


@router.delete("/zones/{zone_id}", response_model=ConstraintSheet)
def delete_zone_limit(
    zone_id: str,
    store: ConstraintStore = Depends(get_constraint_store),
    repository: DatasetRepository = Depends(get_repository),
) -> ConstraintSheet:
    try:
        stored = clear_zone_limit(store.load(), zone_id, _known_zones(repository))
        store.save(stored)
    except ConstraintConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _sheet(store, repository)


@router.post("/validate", response_model=ValidationResult)
def validate_proposal(
    body: ValidateRequest,
    store: ConstraintStore = Depends(get_constraint_store),
    repository: DatasetRepository = Depends(get_repository),
) -> ValidationResult:
    try:
        stored = store.load()
        bundle = repository.get()
        known = set(bundle.memories["irdrop_zone"].astype(str))
        if body.power_cap_unset and (body.use_experimental_scenario or body.global_power_cap_mw is not None):
            raise ConstraintConfigError("A proposal cannot unset the power cap and set a value at the same time.")
        if body.power_cap_unset:
            stored = apply_power_cap(stored, None, False)
        elif body.use_experimental_scenario:
            stored = apply_power_cap(stored, None, True)
        elif body.global_power_cap_mw is not None:
            stored = apply_power_cap(stored, body.global_power_cap_mw, False)
        if body.controller_constraint_enabled is not None:
            stored.controller_constraint_enabled = body.controller_constraint_enabled
        if body.zone_limits_mw is not None:
            for zone_id, limit in body.zone_limits_mw.items():
                if limit is None:
                    stored = clear_zone_limit(stored, zone_id, known)
                else:
                    stored = set_zone_limit(stored, zone_id, limit, known)
        return validate_constraints(stored, bundle.memories, body.memory_ids)
    except ConstraintConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DatasetLoadError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
