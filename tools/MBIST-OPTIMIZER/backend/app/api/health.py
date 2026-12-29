from fastapi import APIRouter, Depends

from app.core.config import settings
from app.core.errors import DatasetLoadError
from app.data.loader import DatasetRepository
from app.data.schema import FILE_NAMES
from app.schemas import HealthResponse

router = APIRouter(tags=["health"])


def get_repository() -> DatasetRepository:
    return _repository


_repository = DatasetRepository(settings.data_dir)


@router.get("/health", response_model=HealthResponse)
def health(repository: DatasetRepository = Depends(get_repository)) -> HealthResponse:
    try:
        repository.get()
    except DatasetLoadError as exc:
        return HealthResponse(status="degraded", dataset_loaded=False, files=[], detail=str(exc))
    return HealthResponse(status="ok", dataset_loaded=True, files=list(FILE_NAMES), detail=None)
