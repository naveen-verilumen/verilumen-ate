# Scan Pattern Recommendation System — Current Approach and Future Plan

## Executive Summary

Scan pattern recommendations will continue to come from Random Forest. On the available evaluation, Random Forest found structured failures sooner than either reinforcement-learning approach that was tested.

Reinforcement learning is not being removed. Both experimental approaches, and the reports that record their results, will be kept. They may be evaluated again when more representative production scan data is available. A future change in production would require a new comparison that shows a reliable improvement over Random Forest. That improvement is not assumed.

## Current Approach: Random Forest

Random Forest is the ranking method used for scan pattern recommendations today. It uses historical scan information to place patterns that are more likely to reveal structured failures earlier in the scan.

The recommendation was compared with two reinforcement-learning methods on the same historical collection: 54 dies, each with 200 scan patterns. For each comparison, one die was held out and scored only after the ranking had been prepared from the other dies. This keeps the die being judged out of the fitting step for that comparison.

The main practical question was how many patterns had to be scanned before half of a die’s structured failures were found. A lower number is better, because useful findings arrive earlier. Random Forest needed 86.5926 patterns on average. The contextual-bandit method needed 96.3333, and the deep Q-network (DQN) method needed 97.4444. In paired die-by-die comparisons, Random Forest reached that halfway point sooner on 21 of the 27 dies that had structured failures, and later on 6, for both reinforcement-learning methods.

Random Forest also had the better average on the three supporting measures: the share of true findings in the first 10 patterns, the share of a die’s findings captured in those 10 patterns, and an overall measure of how early findings appear across the scan. The live recommendation policy was left unchanged after both evaluations.

## Future Opportunity: Reinforcement Learning

Two reinforcement-learning approaches have been evaluated and retained.

The contextual-bandit approach adjusts its ranking from the outcome of patterns it has already chosen. DQN is a separate experimental method that learns a value for each pattern and then recommends the highest-value pattern still available. Neither is connected to the live recommendation path.

On this collection, neither method showed an overall improvement over Random Forest. The gap is clearest in the time required to reach half of the structured failures. The other three measures also favor Random Forest on average, although the early-scan differences are smaller than the halfway-point gap. These results are a reason to keep the current production method, not a reason to discard the experiments.

Both implementations, their evaluation reports, and the saved results will be preserved. When a larger and more representative production set is available, the same kind of held-out comparison can be run again. Reinforcement learning may benefit from a broader range of lots, failure patterns, and scan outcomes. Better performance still has to be measured. It should not be assumed from the method alone.

## Why Additional Production Data Matters

The current evidence comes from one historical collection of 54 dies. Only 27 of those dies had structured failures. The measures of how quickly failures are found use those 27 dies. The first-10 precision measure uses all 54, including dies with nothing to find. Dies from the same lot also share history, so the 54 dies are not 54 fully separate production cases.

That sample is enough to make a careful decision for the data we have. It is not a substitute for ongoing production experience. New lots, new failure patterns, and a larger volume of scans may describe situations the current collection does not cover. Additional data could give reinforcement learning more useful examples, or it could confirm that Random Forest remains the stronger ranking method. Either result would be informative. Neither result is guaranteed before the data is collected and the comparison is repeated.

A future evaluation should again hold out dies that were not used to fit the method being scored, and it should compare reinforcement learning with Random Forest on the same dies and the same measures.

## Comparison of the Current Results

The figures below are the averages reported for the current evaluations. They match in the Random Forest, contextual-bandit, and DQN result files. Values are shown to four decimal places, as in the evaluation reports.

Fewer patterns to reach 50% of structured failures is better. Higher values are better for precision@10, recall@10, and discovery-curve area.

| Approach | Patterns to 50% of structured failures | Precision@10 | Recall@10 | Discovery-curve area |
| --- | --- | --- | --- | --- |
| Random Forest | 86.5926 (n=27) | 0.0889 (n=54) | 0.0508 (n=27) | 0.5465 (n=27) |
| Contextual-bandit RL | 96.3333 (n=27) | 0.0722 (n=54) | 0.0413 (n=27) | 0.5136 (n=27) |
| DQN | 97.4444 (n=27) | 0.0796 (n=54) | 0.0455 (n=27) | 0.5045 (n=27) |

In plain terms:

- **Patterns to 50%** is the average number of patterns scanned before half of that die’s structured failures have been found.
- **Precision@10** is the share of the first 10 recommended patterns that were structured failures.
- **Recall@10** is the share of a die’s structured failures found inside those first 10 patterns.
- **Discovery-curve area** summarizes whether failures tend to appear earlier or later across the full list of 200 patterns. A higher value means earlier discovery.

The sample-size difference is important. Speed of discovery, recall@10, and curve area can be calculated only for the 27 dies that had at least one structured failure. Precision@10 includes all 54 dies. Because many dies come from the same lots, these averages should be read as a comparison on the available collection, not as a large set of unrelated production cases.

## Planned Next Steps

1. Continue using Random Forest for production scan pattern recommendations.
2. Preserve the current reinforcement-learning implementations and their experimental results.
3. Collect additional representative production scan data as it becomes available.
4. Evaluate reinforcement learning with a held-out comparison, using the same dies and measures as the Random Forest comparison.
5. Consider a production change only if that future comparison shows a reliable improvement.

## Conclusion and Current Decision

Random Forest remains the production approach because it is the stronger ranking method on the evidence available now. Reinforcement learning remains a future development path. More production data may create a fair opportunity to improve it, but a change in production will wait for measured results.
