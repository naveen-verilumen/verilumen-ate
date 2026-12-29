from fastapi import APIRouter, Depends

from app.api.dataset import _bundle
from app.api.health import get_repository
from app.data.loader import DatasetRepository
from app.schemas import MarchTimingCatalog, TechniqueProfile
from app.techniques.march_selection.timing import build_march_timing_catalog
from app.techniques.scheduling.profile import build_scheduling_profile

router = APIRouter(tags=["techniques"])


@router.get("/techniques/scheduling", response_model=TechniqueProfile)
def scheduling(repository: DatasetRepository = Depends(get_repository)) -> TechniqueProfile:
    return build_scheduling_profile(_bundle(repository))


@router.get("/techniques/march-timing", response_model=MarchTimingCatalog)
def march_timing(repository: DatasetRepository = Depends(get_repository)) -> MarchTimingCatalog:
    return build_march_timing_catalog(_bundle(repository).memories)
