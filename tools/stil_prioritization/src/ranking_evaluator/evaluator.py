"""M7 Historical Ranking Evaluator."""

import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from historical_ranker import HistoricalRanker, HistoricalRankerConfig
from igxl_parser import IgxlLogParser

from .metrics import pr_auc, precision_at_k, recall_at_k, roc_auc, spearman_correlation


@dataclass(frozen=True)
class ModeMetrics:
    precision_at_1: float
    precision_at_3: float
    precision_at_5: float
    recall_at_1: float
    recall_at_3: float
    recall_at_5: float
    pr_auc: Optional[float]
    roc_auc: Optional[float]


@dataclass(frozen=True)
class EvaluationReport:
    m5_verified_char_fails: int
    m5_verified_prod_fails: int
    char_pattern_metrics: ModeMetrics
    prod_pattern_metrics: ModeMetrics
    char_stil_metrics: ModeMetrics
    prod_stil_metrics: ModeMetrics
    smoothing_sensitivity: Dict[str, float]
    per_file_summary: List[Dict[str, object]]


class RankingEvaluator:
    """Evaluates M6 historical rankings against M2 ground truth and M5 parsed logs."""

    def _compute_mode_metrics(
        self,
        ranked_ids: List[str],
        relevant: Set[str],
    ) -> ModeMetrics:
        return ModeMetrics(
            precision_at_1=precision_at_k(ranked_ids, relevant, 1),
            precision_at_3=precision_at_k(ranked_ids, relevant, 3),
            precision_at_5=precision_at_k(ranked_ids, relevant, 5),
            recall_at_1=recall_at_k(ranked_ids, relevant, 1),
            recall_at_3=recall_at_k(ranked_ids, relevant, 3),
            recall_at_5=recall_at_k(ranked_ids, relevant, 5),
            pr_auc=pr_auc(ranked_ids, relevant),
            roc_auc=roc_auc(ranked_ids, relevant),
        )

    def evaluate(
        self,
        ground_truth_path: Path,
        char_exec_path: Path,
        prod_exec_path: Path,
        char_logs_dir: Path,
        prod_logs_dir: Path,
        output_json_path: Optional[Path] = None,
    ) -> EvaluationReport:
        gt = json.loads(ground_truth_path.read_text(encoding="utf-8"))
        latent_patterns = {
            ap["pattern_id"] for d in gt["dies"] for ap in d["affected_patterns"]
        }
        latent_stil_counts = Counter(
            ap["stil_file"] for d in gt["dies"] for ap in d["affected_patterns"]
        )
        # Top-3 latent STIL files by true failure count as relevant set for STIL-level IR metrics
        top_latent_stils = {sf for sf, _ in latent_stil_counts.most_common(3)}

        # Verify against M5 parsed logs
        parser = IgxlLogParser()
        m5_char_fails = sum(len(d.failing_patterns) for d in parser.parse_directory(char_logs_dir))
        m5_prod_fails = sum(len(d.failing_patterns) for d in parser.parse_directory(prod_logs_dir))

        base_ranker = HistoricalRanker(HistoricalRankerConfig(alpha=1.0, beta=1.0))
        c_report = base_ranker.rank_from_execution_results(char_exec_path)
        p_report = base_ranker.rank_from_execution_results(prod_exec_path)

        c_pat_ids = [r.entity_id for r in c_report.pattern_rankings]
        p_pat_ids = [r.entity_id for r in p_report.pattern_rankings]
        c_stil_ids = [r.entity_id for r in c_report.stil_file_rankings]
        p_stil_ids = [r.entity_id for r in p_report.stil_file_rankings]

        # Smoothing sensitivity on Production STIL-file ranking
        sensitivity: Dict[str, float] = {}
        for a, b in ((0.5, 0.5), (1.0, 1.0), (2.0, 2.0), (5.0, 5.0)):
            rep = HistoricalRanker(HistoricalRankerConfig(alpha=a, beta=b)).rank_from_execution_results(
                prod_exec_path
            )
            ids = [r.entity_id for r in rep.stil_file_rankings]
            sensitivity[f"alpha={a},beta={b}"] = spearman_correlation(p_stil_ids, ids)

        c_by_sf = {r.entity_id: r for r in c_report.stil_file_rankings}
        p_by_sf = {r.entity_id: r for r in p_report.stil_file_rankings}
        total_possible = gt["total_dies"] * 200
        per_file_summary: List[Dict[str, object]] = []
        for i in range(1, 11):
            sf = f"STIL_{i:03d}.stil"
            c_r = c_by_sf[sf]
            p_r = p_by_sf[sf]
            per_file_summary.append(
                {
                    "stil_file": sf,
                    "latent_failures": latent_stil_counts[sf],
                    "char_executions": c_r.executions,
                    "char_failures": c_r.failures,
                    "char_coverage": round(c_r.executions / total_possible, 4),
                    "prod_executions": p_r.executions,
                    "prod_failures": p_r.failures,
                    "prod_coverage": round(p_r.executions / total_possible, 4),
                }
            )

        report = EvaluationReport(
            m5_verified_char_fails=m5_char_fails,
            m5_verified_prod_fails=m5_prod_fails,
            char_pattern_metrics=self._compute_mode_metrics(c_pat_ids, latent_patterns),
            prod_pattern_metrics=self._compute_mode_metrics(p_pat_ids, latent_patterns),
            char_stil_metrics=self._compute_mode_metrics(c_stil_ids, top_latent_stils),
            prod_stil_metrics=self._compute_mode_metrics(p_stil_ids, top_latent_stils),
            smoothing_sensitivity=sensitivity,
            per_file_summary=per_file_summary,
        )

        if output_json_path is not None:
            output_json_path.parent.mkdir(parents=True, exist_ok=True)
            output_json_path.write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")

        return report
