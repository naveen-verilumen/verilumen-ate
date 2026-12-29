"""Plan module M7: universal pin-list ingestion. Deterministic; every guess is reported, never hidden."""
from .pipeline import ingest, IngestError, ALLOWED_EXTENSIONS, FIELDS

__all__ = ["ingest", "IngestError", "ALLOWED_EXTENSIONS", "FIELDS"]
