from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data" / "raw"
DEFAULT_CONSTRAINTS_PATH = PROJECT_ROOT / "config" / "scheduling_constraints.json"
DEFAULT_REPORTS_DIR = PROJECT_ROOT / "reports"
DEFAULT_TRAINING_CONFIG = PROJECT_ROOT / "config" / "technique1_training.json"

SYNTHETIC_NOTICE = (
    "This dataset is synthetic. It was generated for method development and is not "
    "ATE production data. Do not treat labels, times, or detection flags as silicon measurements."
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MBIST_", extra="ignore")

    data_dir: Path = DEFAULT_DATA_DIR
    constraints_path: Path = DEFAULT_CONSTRAINTS_PATH
    reports_dir: Path = DEFAULT_REPORTS_DIR
    training_config_path: Path = DEFAULT_TRAINING_CONFIG
    models_dir: Path = PROJECT_ROOT / "backend" / "models"


settings = Settings()
