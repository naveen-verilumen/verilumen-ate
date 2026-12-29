"""Card-spec adapter interface. The app must run offline (Handbook 5.1), so the default adapter reads the local catalog.
The TDC / MCP adapter is a STUB: it needs the seniors' licence for Advantest's Technical Documentation Center."""
from abc import ABC, abstractmethod


class SpecAdapter(ABC):
    @abstractmethod
    def fetch_spec(self, card_type: str, profile: str = None) -> dict:
        """Return one card's spec as a plain dict (same fields as the catalog Cards sheet)."""


class LocalCatalogAdapter(SpecAdapter):
    def __init__(self, catalog):
        self.catalog = catalog

    def fetch_spec(self, card_type, profile=None):
        profile = profile or self.catalog.default_profile
        df = self.catalog.cards
        row = df[(df.Profile == profile) & (df.Card_Type == card_type)]
        if row.empty:
            raise KeyError(f"{card_type} not in catalog profile {profile}")
        return {k: (None if v != v else v) for k, v in row.iloc[0].to_dict().items()}


class TdcMcpAdapter(SpecAdapter):
    """[F] Future: fetch the spec through the MCP/RAG tool once the TDC licence exists."""
    def fetch_spec(self, card_type, profile=None):
        raise NotImplementedError("TDC/MCP adapter is not implemented: it needs the Advantest TDC licence (plan M1, item F).")
