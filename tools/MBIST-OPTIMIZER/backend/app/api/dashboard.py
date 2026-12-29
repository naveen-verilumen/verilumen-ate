from fastapi import APIRouter, Depends

from app.api.dataset import _bundle
from app.api.health import get_repository
from app.data.loader import DatasetRepository
from app.schemas import DashboardOverview
from app.services.dashboard_service import build_overview
from app.services.pmic_overview_service import build_pmic_overview

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/overview", response_model=DashboardOverview)
def overview(
    dataset: str | None = None,
    repository: DatasetRepository = Depends(get_repository),
) -> DashboardOverview:
    """Return authoritative PMIC-7A SoC architecture overview by default, or legacy raw overview if dataset=raw."""
    if dataset == "raw":
        return build_overview(_bundle(repository))
    return build_pmic_overview()
