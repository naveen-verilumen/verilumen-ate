"""M1: versioned, validated card-spec catalog (file now, TDC/MCP adapter later)."""
from .loader import Catalog, CatalogError, load_catalog, validate_catalog_bytes, DEFAULT_PROFILE  # noqa: F401
