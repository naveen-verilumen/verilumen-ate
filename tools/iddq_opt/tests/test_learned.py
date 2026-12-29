import numpy as np
import pandas as pd

from iddq_opt import compare, learned


def _curves(noise):
    r, t = np.random.default_rng(0), np.arange(1, 81) * 0.5
    return pd.concat(pd.DataFrame({"ecid": f"D{i}", "range_change": rc, "t_ms": t,
                                   "measured_ua": 4 + 8 * np.exp(-t) + r.normal(0, noise, 80)})
                     for i in range(150) for rc in (True, False))


def test_accepted_only_when_it_meets_the_requirement():
    assert learned.train(_curves(0.002))["accepted"]
    assert learned.settle_values(_curves(0.2)) == compare.settle_values(_curves(0.2))


def test_project_dataset_keeps_the_rule(sheets):
    assert learned.settle_values(sheets["settle_curves"]) == compare.settle_values(sheets["settle_curves"])
