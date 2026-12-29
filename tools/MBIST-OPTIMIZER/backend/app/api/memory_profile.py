"""Additive endpoints for the published, read-only memory profile."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import settings
from app.services.memory_profile_service import (
    MemoryProfileNotFound,
    MemoryProfileService,
    MemoryProfileUnavailable,
)


router = APIRouter(
    prefix="/memory-profiles/{architecture_version}/{dataset_version}",
    tags=["memory-profiles"],
)


def get_memory_profile_service(architecture_version: str, dataset_version: str) -> MemoryProfileService:
    try:
        return MemoryProfileService.load(settings.reports_dir, architecture_version, dataset_version)
    except MemoryProfileNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MemoryProfileUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


Profile = Annotated[MemoryProfileService, Depends(get_memory_profile_service)]


@router.get("")
def profile_summary(profile: Profile) -> dict[str, Any]:
    return profile.get_summary()


@router.get("/memories")
def profile_memories(profile: Profile, controller_id: str | None = None,
                     memory_type: str | None = None) -> list[dict[str, Any]]:
    return profile.list_memories(controller_id=controller_id, memory_type=memory_type)


@router.get("/memories/{memory_id}")
def profile_memory(memory_id: str, profile: Profile, include_catalog: bool = False) -> dict[str, Any]:
    try:
        return profile.get_memory(memory_id, include_catalog=include_catalog)
    except MemoryProfileNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/controllers/{controller_id}")
def profile_controller(controller_id: str, profile: Profile) -> dict[str, Any]:
    try:
        return profile.get_controller(controller_id)
    except MemoryProfileNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
