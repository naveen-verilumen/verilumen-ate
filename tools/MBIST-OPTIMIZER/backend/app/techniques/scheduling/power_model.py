"""Session power prediction is unavailable: the CSV has no measured session-power labels."""


def power_model_report() -> dict:
    return {
        "status": "unavailable",
        "model_trained": False,
        "algorithm": None,
        "reason": (
            "Gradient boosting or a small MLP would need session-level measured power labels. "
            "This dataset only has synthetic per-memory test_power_mw. No power model is trained, "
            "and the column is not presented as measured silicon power."
        ),
    }
