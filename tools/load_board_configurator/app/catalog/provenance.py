"""Source and confidence helpers for the catalog."""
CONFIDENCE_TEXT = {
    "A": "cited public Advantest source",
    "B": "engineering assumption close to the real card class - NOT a specification",
    "C": "synthetic stand-in",
}
RANK = {"A": 0, "B": 1, "C": 2}


def weakest(*levels):
    """Worst (lowest) confidence of the given levels; ignores blanks."""
    ls = [x for x in levels if x in RANK]
    return max(ls, key=RANK.get) if ls else None
