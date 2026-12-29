"""Catalog schema and validation. Every problem is reported as {sheet, row, field, message} so the API can return it as a 422.
Row numbers are Excel row numbers (header = row 1, first data row = row 2)."""
import math

FAMILIES = ("DIGITAL", "DPS", "ANALOG_IN", "ANALOG_OUT")
CONFIDENCE = ("A", "B", "C")
YN = ("Y", "N")

# the columns of the card table the engine has always used, in their original order
LEGACY_COLS = ["Slots_per_Card", "Channels_per_Card", "Max_Rate_Mbps", "Resource_Class", "Ch_Max_Current_A", "Ch_Max_Voltage_V", "Max_IO_V"]
# columns added by M1/M2/M3
NEW_COLS = ["IO_V_Min", "Gang_Allowed", "Gang_Max_Channels", "Unlimited_Gang", "Card_Max_Current_A", "Cost_Weight",
            "Vendor_Name", "Platform", "Confidence", "Source_ID"]

CARD_COLUMNS = ["Profile", "Card_Type", "Vendor_Name", "Family", "Slots_per_Card", "Channels_per_Card", "Max_Rate_Mbps",
                "IO_V_Min", "IO_V_Max", "Ch_Max_Current_A", "Ch_Max_Voltage_V", "Gang_Allowed", "Gang_Max_Channels",
                "Unlimited_Gang", "Card_Max_Current_A", "Cost_Weight", "Platform", "Source_ID", "Confidence", "Spec_Date", "Notes"]
SOURCE_COLUMNS = ["Source_ID", "Title", "URL", "Date", "Licence", "Note"]
PROFILE_COLUMNS = ["Profile", "Description", "Platform", "Default"]
FIELD_SOURCE_COLUMNS = ["Profile", "Card_Type", "Field", "Source_ID", "Confidence"]
INVENTORY_COLUMNS = ["Profile", "Card_Type", "Count"]
REQUIRED_SHEETS = ("Cards", "Sources", "Profiles")


def blank(v):
    return v is None or (isinstance(v, float) and math.isnan(v)) or (isinstance(v, str) and not v.strip())


def _num(v):
    if isinstance(v, bool):
        raise ValueError
    x = float(v)
    if not math.isfinite(x):
        raise ValueError
    return x


class Problems(list):
    def add(self, sheet, row, field, message):
        self.append(dict(sheet=sheet, row=row, field=field, message=message))


def validate_tables(t):
    """t = dict of sheet name -> list of row dicts (from the loader). Returns a list of problems (empty = valid)."""
    P = Problems()
    for s in REQUIRED_SHEETS:
        if s not in t:
            P.add(s, None, None, f"required sheet '{s}' is missing")
    if P:
        return P
    if not t["Cards"]:
        P.add("Cards", None, None, "the Cards sheet has no rows")
    if not t["Profiles"]:
        P.add("Profiles", None, None, "the Profiles sheet has no rows")
    if P:
        return P
    cols = set(t["Cards"][0].keys())
    for c in CARD_COLUMNS:
        if t["Cards"] and c not in cols and c not in ("Spec_Date", "Notes"):
            P.add("Cards", 1, c, f"required column '{c}' is missing")
    if P:
        return P
    src_ids, seen_src = set(), set()
    for i, r in enumerate(t["Sources"], start=2):
        sid = r.get("Source_ID")
        if blank(sid):
            P.add("Sources", i, "Source_ID", "Source_ID is empty"); continue
        if sid in seen_src:
            P.add("Sources", i, "Source_ID", f"duplicate Source_ID {sid}")
        seen_src.add(sid); src_ids.add(sid)
        if blank(r.get("Title")):
            P.add("Sources", i, "Title", "Title is empty")
    profiles, defaults = set(), 0
    for i, r in enumerate(t["Profiles"], start=2):
        p = r.get("Profile")
        if blank(p):
            P.add("Profiles", i, "Profile", "Profile name is empty"); continue
        if p in profiles:
            P.add("Profiles", i, "Profile", f"duplicate profile {p}")
        profiles.add(p)
        if str(r.get("Default", "N")).strip().upper() == "Y":
            defaults += 1
    if profiles and defaults != 1:
        P.add("Profiles", None, "Default", f"exactly one profile must have Default = Y (found {defaults})")
    seen = set()
    for i, r in enumerate(t["Cards"], start=2):
        prof, ct = r.get("Profile"), r.get("Card_Type")
        if blank(ct):
            P.add("Cards", i, "Card_Type", "Card_Type is empty"); continue
        if blank(prof) or prof not in profiles:
            P.add("Cards", i, "Profile", f"unknown profile '{prof}' (add it to the Profiles sheet)")
        if (prof, ct) in seen:
            P.add("Cards", i, "Card_Type", f"duplicate card {ct} in profile {prof}")
        seen.add((prof, ct))
        fam = r.get("Family")
        if fam not in FAMILIES:
            P.add("Cards", i, "Family", f"Family must be one of {', '.join(FAMILIES)} (got '{fam}')"); fam = None

        def val(field, lo=None, integer=False, required=False, gt0=False):
            v = r.get(field)
            if blank(v):
                if required:
                    P.add("Cards", i, field, f"{field} is required for {fam or 'this card'}")
                return None
            try:
                x = _num(v)
            except (ValueError, TypeError):
                P.add("Cards", i, field, f"{field} must be a number (got '{v}')"); return None
            if integer and x != int(x):
                P.add("Cards", i, field, f"{field} must be a whole number (got {v})"); return None
            if gt0 and x <= 0:
                P.add("Cards", i, field, f"{field} must be > 0 (got {v})"); return None
            if lo is not None and x < lo:
                P.add("Cards", i, field, f"{field} must be >= {lo} (got {v})"); return None
            return x
        val("Slots_per_Card", 1, True, True)
        val("Channels_per_Card", 1, True, True)
        if fam == "DIGITAL":
            val("Max_Rate_Mbps", required=True, gt0=True)
            lo = val("IO_V_Min", 0, required=True)
            hi = val("IO_V_Max", 0, required=True, gt0=True)
            if lo is not None and hi is not None and lo > hi:
                P.add("Cards", i, "IO_V_Min", f"IO_V_Min ({lo}) must not exceed IO_V_Max ({hi})")
        if fam == "DPS":
            val("Ch_Max_Current_A", required=True, gt0=True)
            val("Ch_Max_Voltage_V", required=True, gt0=True)
            ga = str(r.get("Gang_Allowed", "")).strip().upper()
            if ga not in YN:
                P.add("Cards", i, "Gang_Allowed", "Gang_Allowed must be Y or N")
            ug = str(r.get("Unlimited_Gang", "N")).strip().upper() or "N"
            if ug not in YN:
                P.add("Cards", i, "Unlimited_Gang", "Unlimited_Gang must be Y or N")
            gm = val("Gang_Max_Channels", 1, True)
            if ga == "Y" and ug != "Y" and gm is None:
                P.add("Cards", i, "Gang_Max_Channels", "Gang_Max_Channels is required when Gang_Allowed = Y and Unlimited_Gang is not Y")
            val("Card_Max_Current_A", gt0=True)
        val("Cost_Weight", gt0=True, required=True)
        conf = r.get("Confidence")
        if conf not in CONFIDENCE:
            P.add("Cards", i, "Confidence", f"Confidence must be A, B or C (got '{conf}')")
        sid = r.get("Source_ID")
        if conf in ("A", "B") and blank(sid):
            P.add("Cards", i, "Source_ID", f"Source_ID is required for a confidence-{conf} row")
        if not blank(sid) and sid not in src_ids:
            P.add("Cards", i, "Source_ID", f"Source_ID '{sid}' is not in the Sources sheet")
    for i, r in enumerate(t.get("Field_Sources", []), start=2):
        if (r.get("Profile"), r.get("Card_Type")) not in seen:
            P.add("Field_Sources", i, "Card_Type", f"{r.get('Profile')}/{r.get('Card_Type')} is not a card in the Cards sheet")
        if r.get("Source_ID") not in src_ids and not blank(r.get("Source_ID")):
            P.add("Field_Sources", i, "Source_ID", f"Source_ID '{r.get('Source_ID')}' is not in the Sources sheet")
        if r.get("Confidence") not in CONFIDENCE:
            P.add("Field_Sources", i, "Confidence", "Confidence must be A, B or C")
        if r.get("Field") not in CARD_COLUMNS:
            P.add("Field_Sources", i, "Field", f"unknown field '{r.get('Field')}'")
    for i, r in enumerate(t.get("Profile_Inventory", []), start=2):
        if (r.get("Profile"), r.get("Card_Type")) not in seen:
            P.add("Profile_Inventory", i, "Card_Type", f"{r.get('Profile')}/{r.get('Card_Type')} is not a card in the Cards sheet")
        try:
            n = _num(r.get("Count"))
            if n < 0 or n != int(n) or n > 64:
                raise ValueError
        except (ValueError, TypeError):
            P.add("Profile_Inventory", i, "Count", "Count must be a whole number 0-64")
    return P
