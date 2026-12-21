Verilumen ATE is semiconductor test analysis software for automated test equipment (ATE). It supports ten specialist services for Shmoo characterization, yield analysis, retest, repair, dynamic limits, logs, STIL setup, test time optimization, STIL prioritization and load board configuration. Service status indicates availability only. Identify a stored wafer by its WFR- identifier for wafer-level metrics. TTO is the test time workspace. A reachable service does not imply fresh measurements.

shmoo ML is a classifier for measured voltage and frequency test points. In MBIST characterization, each point records whether the memory built-in self-test passed at those settings. It does not diagnose individual memory cells. Adaptive sampling can reduce the number of points tested, but the classifier alone does not establish elapsed time savings. Its target is pass/fail at a given voltage and frequency. It maps pass/fail outcomes across VDD in volts and frequency in GHz. ShmooPreprocessor validates inputs. ShmooModel uses LightGBM when available and histogram gradient boosting otherwise. Cross-validation holds out complete dies or voltage-frequency pairs. RANSAC fits a line through the highest passing frequency at each voltage. This line can miss disconnected pass regions. Use cv_accuracy, not training accuracy, for validation. The fitted recommendation is not production qualification.

dtl (Dynamic Test Limits) evaluates dynamic test limits and process capability. Cpk is the smaller distance from the mean to a specification limit divided by three standard deviations. It requires the specification limits and a nonzero standard deviation. DTL does not directly shorten a test. It may affect retest volume. No improvement in time or yield is guaranteed. Actual time savings require measured before and after timings and quality validation. A recommendation is not approval.

log_analyzer (Log Analyzer - Engineering) investigates scan failures and ranks patterns. Error and failure line counts summarize a raw log. These counts are not unique failed dies or prediction probabilities.

ra_advisor (RA Advisor) performs redundancy analysis for memory failures. It investigates memory repair with spare rows and columns. Repairability needs an actual bitmap and spare constraints. A simulated bitmap cannot establish whether a particular die is repairable.

retest evaluates recovery after failure. A batch recovery estimate cannot justify an individual device decision without the specific failure event and decision output.

stil handles test setup, scan chains, patterns and timing. A STIL file can describe scan patterns and waveform tables. It does not simulate timing or prove coverage.

test_time covers vector memory and test time optimization (TTO). A savings calculation requires baseline and optimized elapsed time for the same block under identical conditions. Savings equal baseline minus optimized time; negative savings indicate slower execution. Vector compression and test time reduction measure different quantities. A simulation cannot establish escape risk. One percent is ten thousand ppm.

shmoo and Yield Advisor support joint analysis. Comparing a Shmoo run and a die pass/fail summary requires matching lot, wafer and run key. This chat does not have access to matched run data. Compare the voltage-frequency boundary with yield for that run. Die-level comparisons require matching die IDs. If any lot, wafer or run key is missing or differs, the comparison is unavailable. Never combine unmatched results. A boundary alone cannot predict yield.

yield_advisor investigates yield and failing dies. An uploaded die summary uses one PASS or FAIL per unique die. Without attempt sequence it cannot establish first-pass yield. Join observations only when lot, wafer and run key agree. A correlation is not a cause.

timing_comparison | DTL: dynamic test limits affect which devices enter retest. Fewer repeat tests can save time, but changes need quality validation. Shmoo MBIST (memory built-in self-test): adaptive sampling can reduce the number of voltage and frequency points tested during characterization. Classification alone saves no tester time. Measure elapsed time against a comparable baseline before claiming savings. The two workflows have separate mechanisms and budgets.

stil_prioritization (Log Analyzer - Production) orders STIL patterns for earlier failure detection. Changing pattern order alone does not guarantee a shorter full run.

load_board covers load board configuration for the interface between a tester and a device. Confirm pin assignments against the actual board design.
