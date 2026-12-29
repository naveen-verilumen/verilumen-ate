# M1 + M2 + M3 - card catalog, digital card rules, DPS ganging

This zip contains the **whole project** with three plan modules added. Existing behaviour is unchanged by default:
the demo still gives 26 of 32 slots, 9 sites by resources, 8 supported, and 4 sites for the Installed case.

## M1 - versioned card-spec catalog
- `app/data/card_catalog_v1.xlsx` is now the source of the card table (sheets: Cards, Sources, Profiles, Field_Sources, Profile_Inventory, Meta).
  Rebuild it with `python scripts/make_catalog.py`.
- `app/catalog/`: `schema.py` (validation), `loader.py`, `provenance.py`, `tdc_adapter.py` (adapter interface; the TDC/MCP version is a **stub**, it needs your seniors' licence).
- Confidence: **A** = cited public Advantest source, **B** = engineering assumption, **C** = synthetic. Every A/B row has a `Source_ID`; `Field_Sources` gives per-field source and confidence.
- Profiles: `default` = the seven original demo cards (reproduces every old number). `exa_scale_reference` = Pin Scale 400/1600/5000, Multilevel Serial, XPS256, XHC32 (+ the two analog stand-ins).
- API: `GET /api/catalog?profile=...`, `POST /api/catalog/validate` (422 names sheet, row and field), `GET /api/config/defaults?profile=...`; `/api/analyze` takes `catalog_profile`.
- What Advantest actually publishes (checked against the 2020 and 2024 press releases): PS5000 256 ch and 5 Gbit/s; XPS256 unlimited ganging; XHC32 32 ch, up to 640 A per instrument, unlimited ganging.
  Everything else (slots, I/O voltage ranges, voltage limits, XPS256 1 A per channel, XHC32 20 A per channel = 640/32) is marked B with the reason.

## M2 - digital card compatibility and spill-over (`app/engine/rules.py`)
- Eligibility: rate <= card max rate **and** `IO_V_Min <= pin voltage <= IO_V_Max`. A 1.8 V pin never goes on a 1.2 V-only card.
- `card_strategy` (API field, Project page): `cheapest_first` (default), `spare_first`, `fewest_slots`.
- Reason code for every placement, shown as the new **Reason** column of Pin_Map: `PREFERRED`, `HIGH_SPEED_REQUIRED`, `SPILL_FROM_<card>`, `UNMAPPED`.
- Differential pairs still stay adjacent on one card. `verify_plan` now also checks the I/O voltage range and that every placement has a reason.

## M3 - DPS ganging (`app/engine/ganging.py`)
- A DPS type is a candidate for a rail when the voltage fits, the gang is allowed, the gang is within `Gang_Max_Channels` (or the card has `Unlimited_Gang`) and the gang fits on one card.
- Rejected candidates are listed per rail with a code: `VOLTAGE`, `GANG_NOT_ALLOWED`, `GANG_LIMIT`, `GANG_EXCEEDS_CARD`, `NO_CHANNELS`.
  Power_Allocation gets the new columns `Card_Type`, `Selection` (`RANK1`, `FALLBACK_FROM_<type>`, `UNPLACED`, `NO_CANDIDATE`) and `Rejected_Candidates`.
- `gang_rank`: `legacy` (default, today's HC-threshold behaviour) or `cost` (lowest Cost_Weight x share of a card, then highest headroom).
- New risk: a DPS card whose rails need more than its `Card_Max_Current_A` (only where the catalog has that value, e.g. XHC32 640 A).

## Not done / limits (be honest in the demo)
- A gang that needs more than one card is **rejected with a reason**, not split across cards (unlimited ganging across cards is not modelled).
- `Cost_Weight` values are synthetic (C). `Card_Max_Current_A` is known only for XHC32.
- The split modules (`planner.py`, `verify.py`, ...) were not changed; the running engine is `lb_configurator_legacy.py` (and its identical copy `lb_configurator.py`).
- The dashboard has no catalog **editor** yet; validation is by API. The profile, card preference and ganging ranking are selectable on the Project page.
- I did not open the dashboard in a browser here; type check, 15 frontend tests, the build and all backend tests were run.
