"""M9 request models. Bounds are enforced here so bad input gets a 422 JSON error."""
from typing import Dict, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device: str = Field("DEMO-SOC-A", min_length=1, max_length=64, pattern=r"^[A-Za-z0-9 ._\-]+$")
    target_sites: int = Field(8, ge=1, le=32)
    scenario: Literal["target", "installed"] = "target"
    pinlist_id: Optional[str] = Field(None, pattern=r"^[0-9a-f]{16}$")
    inventory: Optional[Dict[str, int]] = None                      # card type -> count (installed scenario)
    card_overrides: Optional[Dict[str, Dict[str, float]]] = None    # card type -> {field: value}
    total_slots: Optional[int] = Field(None, ge=1, le=128)
    utility_lines: Optional[int] = Field(None, ge=0, le=512)
    use_advisor: bool = True
    catalog_profile: str = Field("default", min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_\-]+$")     # M1: which card set
    card_strategy: Literal["cheapest_first", "spare_first", "fewest_slots"] = "cheapest_first"           # M2
    gang_rank: Literal["legacy", "cost"] = "legacy"                                                      # M3
    strategy: Literal["capacity_first", "site_affinity"] = "capacity_first"   # M5: packing strategy


class RemapRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mapping: Dict[str, str]                                          # field -> source column name ("" = not present)
    sheet: Optional[str] = Field(None, max_length=64)


class RailsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rails: Optional[list[Dict[str, object]]] = Field(None, max_length=64)
    use_demo: bool = False
