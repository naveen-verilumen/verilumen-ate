"""Synthetic IG-XL Datalog Renderer (M4)."""

import json
from pathlib import Path
from typing import Any, Dict, List

from .config import IgxlLogConfig


class SyntheticIgxlLogRenderer:
    """Renders structured ATE execution results into IG-XL-style .log files."""

    def __init__(self, config: IgxlLogConfig | None = None) -> None:
        self.config = config or IgxlLogConfig()

    def _render_header(self) -> List[str]:
        return [
            "Datalog report",
            f"Job:        {self.config.job}",
            f"Lot:        {self.config.lot}",
            f"Wafer:      {self.config.wafer}",
            f"Operator:   {self.config.operator}",
            f"Start Time: {self.config.start_time}",
            f"Tester:     {self.config.tester}",
            f"IG-XL Ver:  {self.config.igxl_ver}",
            "",
        ]

    def _render_site_header(self, site: int, x: int, y: int) -> List[str]:
        return [
            "=========================================================",
            f"Site: {site}   X: {x}   Y: {y}",
            "=========================================================",
            "Test#  Site  Test Name          Pin         Channel   Low Limit    Measured     High Limit   Force         Status",
            "------------------------------------------------------------------------------------------------------------------",
            f"1000   {site}     Continuity_Neg     VDD_CORE    101.0     -0.900 V     -0.408 V     -0.200 V     -100.000 uA   PASS",
            f"1001   {site}     Continuity_Neg     SCAN_IN_0   104.0     -0.900 V     -0.449 V     -0.200 V     -100.000 uA   PASS",
            f"1002   {site}     Continuity_Neg     SCAN_OUT_0  105.0     -0.900 V     -0.415 V     -0.200 V     -100.000 uA   PASS",
            "",
            f"2000   {site}     IDDQ_Standby       VDD_CORE    101.0      0.000 mA     1.438 mA     5.000 mA      0.900 V    PASS",
            "",
            "",
        ]

    def _render_die_log(
        self,
        die_exec: Dict[str, Any],
        site: int = 0,
        x: int = 10,
        y: int = -10,
    ) -> str:
        lines = self._render_header()
        lines.extend(self._render_site_header(site, x, y))

        failing_pats = [p for p in die_exec["patterns"] if p["execution_result"] == "FAIL"]
        if failing_pats:
            lines.append(
                f"{self.config.functional_test_number}   {site}     "
                f"{self.config.functional_test_name:<68} FAIL"
            )
            for pat in failing_pats:
                lines.append(f"Pattern:  {pat['pattern_id']}.pat")
                for ev in pat["failure_evidence"]:
                    lines.extend(
                        [
                            f"Cycle:     {ev['cycle']:<10} Vector: {ev['vector']:<10} Repeat: {ev['repeat']}",
                            "Pin Name      Channel   Expected   Actual   Pin State",
                            "------------------------------------------------------",
                            f"{ev['pin_name']:<13} {ev['channel']:<9} {ev['expected']:<10} {ev['actual']:<8} {ev['pin_state']}",
                            "",
                        ]
                    )

        overall = die_exec["overall_result"]
        if overall == "FAIL":
            bin_num = self.config.fail_bin
            soft_bin = self.config.fail_soft_bin
        else:
            bin_num = self.config.pass_bin
            soft_bin = self.config.pass_soft_bin

        lines.extend(
            [
                "------------------------------------------------------",
                f"Site: {site}   Bin: {bin_num} (SoftBin: {soft_bin})   Result: {overall}",
                f"Total Execution Time: {die_exec['total_execution_time_s']:.3f} s",
            ]
        )
        return "\n".join(lines)

    def render_from_execution_results(
        self,
        execution_results_path: Path,
        output_dir: Path,
    ) -> List[Path]:
        """Render one .log file per die from an M3 execution results JSON."""
        data = json.loads(execution_results_path.read_text(encoding="utf-8"))
        output_dir.mkdir(parents=True, exist_ok=True)
        written: List[Path] = []

        for idx, die_exec in enumerate(data["dies"]):
            die_id = die_exec["die_id"]
            x = 10 + (idx % 10)
            y = -10 - (idx // 10)
            log_text = self._render_die_log(die_exec, site=0, x=x, y=y)
            log_path = output_dir / f"{die_id}.log"
            log_path.write_text(log_text, encoding="utf-8")
            written.append(log_path)

        return written
