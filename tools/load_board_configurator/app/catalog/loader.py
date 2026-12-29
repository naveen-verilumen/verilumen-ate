"""Catalog loader: reads card_catalog_v1.xlsx, validates it, and returns the pandas spec table the engine already uses."""
import io, os

import numpy as np
import pandas as pd

from . import schema
from .provenance import CONFIDENCE_TEXT

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CATALOG = os.path.join(os.path.dirname(HERE), "data", "card_catalog_v1.xlsx")
DEFAULT_PROFILE = "default"


class CatalogError(Exception):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(f"{p['sheet']} row {p['row']} {p['field']}: {p['message']}" for p in self.problems[:5]))


def _tables(source):
    x = pd.read_excel(source, sheet_name=None, engine="openpyxl")
    t = {}
    for name, df in x.items():
        df = df.astype(object).where(df.notna(), None)
        t[name] = df.to_dict("records")
    return t


def validate_catalog_bytes(data):
    """Return a list of problems for an uploaded catalog file (empty = valid). Never raises on bad content."""
    try:
        t = _tables(io.BytesIO(data))
    except Exception:                                    # noqa: BLE001 - never echo parser text
        return [dict(sheet=None, row=None, field=None, message="Could not read the file as an .xlsx catalog")]
    return list(schema.validate_tables(t))


class Catalog:
    def __init__(self, tables):
        problems = schema.validate_tables(tables)
        if problems:
            raise CatalogError(problems)
        self.cards = pd.DataFrame(tables["Cards"])
        self.sources = pd.DataFrame(tables["Sources"])
        self.profiles = pd.DataFrame(tables["Profiles"])
        self.field_sources = pd.DataFrame(tables.get("Field_Sources", []), columns=schema.FIELD_SOURCE_COLUMNS)
        self.inventory_rows = pd.DataFrame(tables.get("Profile_Inventory", []), columns=schema.INVENTORY_COLUMNS)
        meta = {r["Key"]: r["Value"] for r in tables.get("Meta", [])}
        self.version = str(meta.get("catalog_version", "unknown"))
        self.default_profile = str(self.profiles[self.profiles.Default.astype(str).str.upper() == "Y"].iloc[0]["Profile"])

    def profile_names(self):
        return list(self.profiles.Profile)

    def _check(self, profile):
        if profile not in set(self.profiles.Profile):
            raise KeyError(f"unknown catalog profile: {profile}")

    def spec(self, profile=None):
        """The card table the engine uses: index Card_Type, original columns first, then the new ones."""
        profile = profile or self.default_profile
        self._check(profile)
        c = self.cards[self.cards.Profile == profile].reset_index(drop=True)
        yn = lambda s: s.map(lambda v: str(v).strip().upper() == "Y")
        out = pd.DataFrame(dict(
            Card_Type=c.Card_Type,
            Slots_per_Card=c.Slots_per_Card.astype("int64"),
            Channels_per_Card=c.Channels_per_Card.astype("int64"),
            Max_Rate_Mbps=pd.to_numeric(c.Max_Rate_Mbps, errors="coerce").astype("float64"),
            Resource_Class=c.Family,
            Ch_Max_Current_A=pd.to_numeric(c.Ch_Max_Current_A, errors="coerce").astype("float64"),
            Ch_Max_Voltage_V=pd.to_numeric(c.Ch_Max_Voltage_V, errors="coerce").astype("float64"),
            Max_IO_V=pd.to_numeric(c.IO_V_Max, errors="coerce").astype("float64"),
            IO_V_Min=pd.to_numeric(c.IO_V_Min, errors="coerce").astype("float64"),
            Gang_Allowed=yn(c.Gang_Allowed.fillna("N")),
            Gang_Max_Channels=pd.to_numeric(c.Gang_Max_Channels, errors="coerce").astype("float64"),
            Unlimited_Gang=yn(c.Unlimited_Gang.fillna("N")),
            Card_Max_Current_A=pd.to_numeric(c.Card_Max_Current_A, errors="coerce").astype("float64"),
            Cost_Weight=pd.to_numeric(c.Cost_Weight, errors="coerce").astype("float64"),
            Vendor_Name=c.Vendor_Name, Platform=c.Platform, Confidence=c.Confidence, Source_ID=c.Source_ID))
        return out.set_index("Card_Type")

    def inventory(self, profile=None):
        """Default installed inventory of a profile (synthetic, category C) or None if none is defined."""
        profile = profile or self.default_profile
        self._check(profile)
        r = self.inventory_rows[self.inventory_rows.Profile == profile]
        return {str(k): int(v) for k, v in zip(r.Card_Type, r.Count)} if len(r) else None

    def to_api(self, profile=None):
        profile = profile or self.default_profile
        self._check(profile)
        c = self.cards[self.cards.Profile == profile]
        fs = self.field_sources[self.field_sources.Profile == profile]
        cards = []
        for r in c.itertuples():
            f = {x.Field: dict(source_id=x.Source_ID, confidence=x.Confidence) for x in fs[fs.Card_Type == r.Card_Type].itertuples()}
            row = {k: (None if (isinstance(v, float) and v != v) else v) for k, v in r._asdict().items() if k != "Index"}
            row["field_sources"] = f
            cards.append(row)
        used = {x["Source_ID"] for x in cards if x["Source_ID"]} | set(fs.Source_ID.dropna())
        src = self.sources[self.sources.Source_ID.isin(used)]
        return dict(catalog_version=self.version, profile=profile, profiles=self.profiles.astype(object).where(self.profiles.notna(), None).to_dict("records"),
                    confidence_levels=CONFIDENCE_TEXT, cards=cards,
                    sources=src.astype(object).where(src.notna(), None).to_dict("records"))


def load_catalog(path=None):
    return Catalog(_tables(path or DEFAULT_CATALOG))
