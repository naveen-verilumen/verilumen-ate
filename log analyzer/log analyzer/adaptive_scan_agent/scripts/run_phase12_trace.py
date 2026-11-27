"""Refit the live forest for LOT_1/DIE_04 and write the decision trace."""

from evaluation.phase12_trace import run_phase12_trace, write_phase12_reports


def main() -> None:
    results = run_phase12_trace()
    write_phase12_reports(results)
    reproduction = results["reproduction"]
    print(
        "phase12 P38",
        reproduction["p38_probability"],
        "rank",
        reproduction["p38_rank"],
        "trees>=0.5",
        reproduction["p38_trees_at_least_half"],
        "P100",
        reproduction["p100_probability"],
        "rank",
        reproduction["p100_rank"],
        "P110 updated",
        reproduction["p110_updated_probability"],
        "next",
        results["recommendation_sequence"][0]["next_recommendation"],
        flush=True,
    )


if __name__ == "__main__":
    main()
