"""Build the presentation PDF from the saved Phase 12 decision trace.

The script reads reports/phase12_decision_trace.json. It does not refit the
forest and it does not write any other project artifact.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from reportlab.lib.colors import Color, white
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    CondPageBreak,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import Flowable
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parents[1]
TRACE_PATH = ROOT / "reports" / "phase12_decision_trace.json"
PDF_PATH = ROOT / "reports" / "PHASE12_ADAPTIVE_SCAN_DECISION_TRACE.pdf"

NAVY = Color(0.106, 0.227, 0.294)
BLUE = Color(0.122, 0.306, 0.475)
TEAL = Color(0.059, 0.424, 0.424)
GOLD = Color(0.769, 0.639, 0.353)
INK = Color(0.141, 0.188, 0.216)
MUTED = Color(0.361, 0.420, 0.463)
PALE = Color(0.957, 0.969, 0.984)
CALLOUT = Color(0.906, 0.941, 0.973)
WARM = Color(0.984, 0.953, 0.894)
LINE = Color(0.816, 0.843, 0.871)
ROW = Color(0.945, 0.953, 0.961)

PAGE_W, PAGE_H = A4
LEFT = 16 * mm
RIGHT = 16 * mm
TOP = 16 * mm
BOTTOM = 14 * mm


def main() -> None:
    before = _fingerprint(ROOT)
    trace = json.loads(TRACE_PATH.read_text(encoding="utf-8"))
    _require_trace(trace)
    doc = _document()
    doc.multiBuild(_story(trace))
    after = _fingerprint(ROOT)
    after.pop(PDF_PATH.relative_to(ROOT).as_posix(), None)
    if before != after:
        raise SystemExit("Generating the PDF changed a protected file.")
    if not PDF_PATH.is_file() or PDF_PATH.stat().st_size < 1000:
        raise SystemExit("The PDF was not written.")
    pages = _page_count(PDF_PATH)
    print(f"wrote {PDF_PATH} pages {pages} bytes {PDF_PATH.stat().st_size}", flush=True)


def _document() -> BaseDocTemplate:
    doc = TraceDoc(
        str(PDF_PATH),
        pagesize=A4,
        leftMargin=LEFT,
        rightMargin=RIGHT,
        topMargin=TOP + 6 * mm,
        bottomMargin=BOTTOM + 4 * mm,
        title="Adaptive Scan Pattern Recommendation",
        author="Adaptive scan pattern recommendation project",
    )
    frame = Frame(LEFT, BOTTOM + 4 * mm, PAGE_W - LEFT - RIGHT, PAGE_H - TOP - BOTTOM - 12 * mm, id="body")
    doc.addPageTemplates([PageTemplate(id="body", frames=[frame], onPage=_decorate)])
    return doc


class TraceDoc(BaseDocTemplate):
    def afterFlowable(self, flowable) -> None:
        content = getattr(flowable, "_content", None)
        if content:
            for child in content:
                self.afterFlowable(child)
            return
        if isinstance(flowable, Paragraph) and flowable.style.name == "SectionHead":
            text = flowable.getPlainText()
            key = "sec-" + str(self.page) + "-" + text
            self.canv.bookmarkPage(key)
            try:
                self.canv.addOutlineEntry(text, key, level=0, closed=False)
            except Exception:
                pass
            self.notify("TOCEntry", (0, text, self.page, key))


def _decorate(canvas, doc) -> None:
    canvas.saveState()
    page = canvas.getPageNumber()
    if page > 1:
        canvas.setFillColor(NAVY)
        canvas.rect(0, PAGE_H - 12 * mm, PAGE_W, 12 * mm, fill=1, stroke=0)
        canvas.setFillColor(GOLD)
        canvas.rect(0, PAGE_H - 12.8 * mm, PAGE_W, 0.8 * mm, fill=1, stroke=0)
        canvas.setFillColor(white)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(LEFT, PAGE_H - 7.5 * mm, "Adaptive Scan Pattern Recommendation")
        canvas.drawRightString(PAGE_W - RIGHT, PAGE_H - 7.5 * mm, "LOT_1 / DIE_04")
    canvas.setFillColor(GOLD)
    canvas.rect(0, 0, PAGE_W, 2.2 * mm, fill=1, stroke=0)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(LEFT, 6 * mm, "End-to-End ML Decision Trace")
    canvas.drawRightString(PAGE_W - RIGHT, 6 * mm, str(page))
    canvas.restoreState()


def _story(trace: dict) -> list:
    styles = _styles()
    toc = TableOfContents()
    toc.dotsMinLevel = 0
    toc.levelStyles = [styles["TOCEntry"]]
    story = [
        *_cover(styles),
        PageBreak(),
        Paragraph("Contents", styles["ContentsTitle"]),
        Spacer(1, 4 * mm),
        toc,
        PageBreak(),
    ]
    sections = [
        _problem(styles),
        _components(styles),
        _history(trace, styles),
        _features(trace, styles),
        _forest_idea(styles),
        _p38(trace, styles),
        _p38_vs_p100(trace, styles),
        _tree_28(trace, styles),
        _different_trees(trace, styles),
        _average(trace, styles),
        _importance(trace, styles),
        _execute(trace, styles),
        _introduce_nb(trace, styles),
        _calculation(trace, styles),
        _why_p110(trace, styles),
        _before_after(trace, styles),
        _sequence(trace, styles),
        _architecture(styles),
        _not_doing(styles),
        _adaptive(styles),
        _takeaway(trace, styles),
        _notes(trace, styles),
    ]
    for section in sections:
        story.append(CondPageBreak(48 * mm))
        story.extend(section)
    return story


def _cover(styles) -> list:
    return [
        Spacer(1, 8 * mm),
        Paragraph("ADAPTIVE SCAN PATTERN RECOMMENDATION", styles["CoverKicker"]),
        Spacer(1, 3 * mm),
        Paragraph("How Random Forest and Naive Bayes Work Together to Select the Next Scan Pattern", styles["CoverTitle"]),
        Spacer(1, 4 * mm),
        Paragraph("Case study: LOT_1 / DIE_04", styles["CoverCase"]),
        Spacer(1, 6 * mm),
        StackDiagram(
            [
                "Historical dies",
                "Feature engineering",
                "Random Forest",
                "Initial pattern ranking",
                "Execute pattern",
                "PASS / FAIL",
                "Naive Bayes update",
                "Updated ranking",
                "Next pattern",
            ]
        ),
        Spacer(1, 8 * mm),
        Paragraph("End-to-End Decision Trace", styles["CoverFoot"]),
    ]


def _problem(styles) -> list:
    return [
        Paragraph("The problem", styles["SectionHead"]),
        Paragraph(
            "A die has 200 scan patterns available. The practical question is which pattern to run first, then second, then third, and so on.",
            styles["Body"],
        ),
        Paragraph(
            "A fixed list would always run P1, then P2, then P3, through P200. This agent does something different. It chooses a pattern, the pattern is executed, the PASS or FAIL result comes back, and the ranking is updated before the next choice.",
            styles["Body"],
        ),
        StackDiagram(
            [
                "Model chooses the best remaining pattern",
                "Run that pattern",
                "Observe PASS or FAIL",
                "Update what the agent believes",
                "Choose the next pattern",
            ]
        ),
        Spacer(1, 3 * mm),
        Callout("This loop is what makes the system adaptive rather than a single static list."),
    ]


def _components(styles) -> list:
    rows = [
        ["Component", "Question it answers", "Role"],
        ["Random Forest", "What should I believe before testing this die?", "Creates the initial probability for every pattern."],
        ["Naive Bayes", "What did this die's observations teach me?", "Updates those probabilities after each PASS or FAIL."],
        ["Adaptive agent", "Which pattern that I have not run should I run next?", "Selects the highest remaining rank."],
    ]
    table = _table(rows, [38 * mm, 62 * mm, 68 * mm], styles)
    return [
        Paragraph("What each component does", styles["SectionHead"]),
        Paragraph(
            "Three pieces take turns. Only the first one looks at the historical feature table. The second one looks at results from the die being tested. The third one only has to pick the top pattern that has not been run yet.",
            styles["Body"],
        ),
        table,
        Spacer(1, 4 * mm),
        Callout("Random Forest gives the starting belief. Naive Bayes changes that belief as evidence arrives."),
    ]


def _history(trace: dict, styles) -> list:
    return [
        Paragraph("Historical data for this case", styles["SectionHead"]),
        Paragraph(
            f"The case is {trace['lot_id']} / {trace['die_id']}. The model is built from {trace['n_history_dies']} other dies. There are {trace['n_patterns']} candidate patterns and {trace['n_features']} features. The training table has {trace['n_training_rows']} rows, one for each history die and each pattern.",
            styles["Body"],
        ),
        Paragraph(
            f"The target column is <font face='Courier'>{trace['target']}</font>. A value of 1 means that history die has a structured failure on that pattern. A value of 0 means it does not. That label is not the same thing as the compare result. Compare is PASS when fail_records is 0 and FAIL when fail_records is greater than 0.",
            styles["Body"],
        ),
        Callout(
            "The held-out die's hidden structured-failure labels are not given to the recommender. They are not features, not training targets for this die, and not an input to the next-pattern choice."
        ),
        Spacer(1, 3 * mm),
        Paragraph("The allowed path", styles["SubHead"]),
        StackDiagram(["53 historical dies", "30 features per pattern", "Random Forest and Naive Bayes tables"]),
        Spacer(1, 3 * mm),
        Paragraph("The path that is not used", styles["SubHead"]),
        StackDiagram(["Current die's hidden structured labels", "Not passed into the model"]),
        Paragraph(
            "The live recommender refits the forest for this held-out die. It does not load a saved forest. The file models/phase3/model_config.json describes an older logistic-regression setup, not this forest.",
            styles["Body"],
        ),
    ]


def _features(trace: dict, styles) -> list:
    groups = trace["feature_groups"]
    blurbs = {
        "pattern_id": "The pattern number, from 1 to 200.",
        "historical_structured_failure_count": "How many of the 53 history dies had this pattern as a structured failure.",
        "historical_structured_failure_rate": "That count divided by 53.",
        "historical_structured_lot_count": "How many distinct history lots contain at least one structured failure on this pattern.",
        "historical_mean_fail_records_on_structured_hits": "Average fail-record count on history dies where this pattern was a structured failure.",
        "same_lot_historical_structured_failure_count": "Structured-failure count using only the other dies from LOT_1.",
        "same_lot_historical_structured_failure_rate": "That same-lot count divided by the number of same-lot history dies.",
    }
    blocks = [
        ("1. Pattern identity", groups["pattern_identity"]),
        ("2. Historical frequency", groups["frequency"]),
        ("3. Historical lot information", groups["historical_lot"]),
        ("4. Severity", groups["severity"]),
        ("5. Vector indicators", groups["vector"]),
        ("6. Same-lot historical features", groups["same_lot"]),
    ]
    story = [
        Paragraph("The 30 features the forest actually sees", styles["SectionHead"]),
        Paragraph(
            "A feature is one number the model is allowed to look at. These are the exact names in the model, in model order. A vector indicator is 1 when that log-vector id appears on a historical structured hit for the pattern, and 0 otherwise. Their physical scan-chain meaning has not been established.",
            styles["Body"],
        ),
    ]
    for title, names in blocks:
        story.append(Paragraph(title, styles["SubHead"]))
        if names and names[0].startswith("hist_vector_"):
            story.append(
                Paragraph(
                    "Every name in this group is the same kind of indicator. The value is 1 when that log-vector id appears on a historical structured hit for the pattern, and 0 otherwise.",
                    styles["Body"],
                )
            )
            cells = names + [""] * ((3 - len(names) % 3) % 3)
            grid = [cells[index : index + 3] for index in range(0, len(cells), 3)]
            story.append(_table(grid, [58 * mm, 58 * mm, 58 * mm], styles, font=8, header=False))
            continue
        for name in names:
            story.append(Paragraph(f"<font face='Courier' size='8'>{name}</font>  {blurbs[name]}", styles["Tight"]))
    focus = {row["pattern_id"]: row for row in trace["focus_features"]}
    header = ["Feature", "P38", "P45", "P110", "P100"]
    body = [header]
    for name in trace["feature_names"]:
        body.append([name, *[_cell(focus[pid]["features"][name], name) for pid in (38, 45, 110, 100)]])
    story.extend(
        [
            Spacer(1, 3 * mm),
            Paragraph("Actual model input for the four patterns in this trace", styles["SubHead"]),
            Paragraph(
                "For these four patterns the imputed row matches the raw feature row, so these are the numbers the trees compare with their thresholds.",
                styles["Body"],
            ),
            _table(body, [78 * mm, 22 * mm, 22 * mm, 24 * mm, 22 * mm], styles, font=7),
        ]
    )
    return story


def _forest_idea(styles) -> list:
    return [
        Paragraph("A Random Forest is a group of decision trees", styles["SectionHead"]),
        Paragraph(
            "Each tree asks a series of yes/no questions and ends at a leaf. The leaf states a class-1 probability: the tree's score that the row belongs to the structured-failure class. One tree can be brittle. The forest asks 100 trees and averages their probabilities.",
            styles["Body"],
        ),
        ForestDiagram(),
        Spacer(1, 3 * mm),
        Paragraph(
            "The diagram is the structure, not a claim that three particular trees are the model. The fitted forest contains 100 trees, indexed 0 through 99. The score used for ranking is their average.",
            styles["Body"],
        ),
    ]


def _p38(trace: dict, styles) -> list:
    row = _focus(trace, 38)
    trees = trace["trees"]["38"]
    return [
        Paragraph("Why P38 is the first recommendation", styles["SectionHead"]),
        Paragraph(
            "P38 is selected because the average of its 100 tree probabilities is the highest score among the 200 patterns. No result from DIE_04 has been used yet. This is the static prior.",
            styles["Body"],
        ),
        MetricStrip(
            [
                ("Historical failures", "3 / 53"),
                ("Historical rate", _n(row["historical_rate"], 6)),
                ("Class-1 probability", _n(trees["rf_probability"], 10)),
                ("Rank", "#1"),
                ("Trees at or above 0.5", f"{trees['count_at_least_half']} / 100"),
            ]
        ),
        Spacer(1, 3 * mm),
        Callout(
            "The Random Forest assigns P38 a class-1 probability of "
            f"{_n(trees['rf_probability'], 10)}. That number is not a historical failure rate. "
            f"The historical rate is {_n(row['historical_rate'], 6)}, which is 3 divided by 53."
        ),
    ]


def _p38_vs_p100(trace: dict, styles) -> list:
    left = _focus(trace, 38)
    right = _focus(trace, 100)
    t38 = trace["trees"]["38"]
    t100 = trace["trees"]["100"]
    rows = [
        ["Metric", "P38", "P100"],
        ["Historical failures", "3 / 53", "5 / 53"],
        ["Historical rate", _n(left["historical_rate"], 6), _n(right["historical_rate"], 6)],
        ["RF class-1 probability", _n(t38["rf_probability"], 6), _n(t100["rf_probability"], 6)],
        ["Rank", "1", "160"],
        ["Trees with probability >= 0.5", f"{t38['count_at_least_half']} / 100", f"{t100['count_at_least_half']} / 100"],
    ]
    shap = _shap_sentence(trace)
    return [
        Paragraph("P38 ranks above P100", styles["SectionHead"]),
        Paragraph(
            "P100 failed more often in the history. A rule that only sorted by failure count would place P100 ahead of P38. This forest does the opposite.",
            styles["Body"],
        ),
        _table(rows, [70 * mm, 45 * mm, 45 * mm], styles),
        Spacer(1, 3 * mm),
        Callout("Random Forest is not simply sorting patterns by historical failure frequency. It uses the combination of all 30 features."),
        Paragraph(shap, styles["Body"]),
    ]


def _tree_28(trace: dict, styles) -> list:
    path = _path(trace, 38, trace["selected_trees"]["p38_support"])
    probability = trace["trees"]["38"]["tree_probabilities"][path["tree_index"]]
    steps = []
    notes = []
    for step in path["steps"]:
        side = "LEFT" if step["direction"] == "left" else "RIGHT"
        relation = "at or below" if step["direction"] == "left" else "above"
        steps.append(
            f"{step['feature']}\nvalue {_n(step['feature_value'], 6)}   threshold {_n(step['threshold'], 6)}   {side}"
        )
        notes.append(
            f"Question {step['step']}: {step['feature']} is {_n(step['feature_value'], 6)}, which is {relation} {_n(step['threshold'], 6)}. Tree {path['tree_index']} goes {side}."
        )
    leaf = path["leaf"]
    steps.append(
        f"LEAF node {leaf['leaf_node_id']}\nclass-1 probability {_n(leaf['class_1_probability'], 6)}"
    )
    return [
        Paragraph(f"How tree {path['tree_index']} scores P38", styles["SectionHead"]),
        Paragraph(
            f"Tree {path['tree_index']} gives P38 its highest class-1 probability in this forest, {_n(probability, 6)}. It asks {len(path['steps'])} yes/no questions. Left means the value is less than or equal to the threshold. Right means the value is greater. These questions are the path through this one tree. They are not the whole forest.",
            styles["Body"],
        ),
        StackDiagram(steps, height=16 * mm),
        Spacer(1, 2 * mm),
        Paragraph(
            f"The leaf stores weighted class 0 = {_n(leaf['weighted_class_0'], 6)} and weighted class 1 = {_n(leaf['weighted_class_1'], 6)}. "
            f"{leaf['n_node_samples']} unweighted training rows reached it. The probability is the class-1 weight divided by the sum of the weights.",
            styles["Body"],
        ),
        *[Paragraph(note, styles["Tight"]) for note in notes],
    ]


def _different_trees(trace: dict, styles) -> list:
    selected = trace["selected_trees"]
    cards = [
        ("Tree 28, strongest P38 tree", trace["trees"]["38"]["tree_probabilities"][selected["p38_support"]]),
        ("Tree 0, lowest P38 tree", trace["trees"]["38"]["tree_probabilities"][selected["p38_reject"]]),
        ("Tree 32, middle P38 tree", trace["trees"]["38"]["tree_probabilities"][selected["p38_middle"]]),
        ("Tree 93, strongest P100 tree", trace["trees"]["100"]["tree_probabilities"][selected["p100_support"]]),
    ]
    rows = [["Tree", "What it is in this fit", "Class-1 probability"]]
    descriptions = [
        (28, "Highest P38 score", cards[0][1]),
        (0, "Lowest P38 score, and also the lowest P100 score", cards[1][1]),
        (32, "Closest to the median P38 score", cards[2][1]),
        (93, "Highest P100 score", cards[3][1]),
    ]
    for index, label, value in descriptions:
        rows.append([str(index), label, _n(value, 6)])
    return [
        Paragraph("Different trees score the same pattern differently", styles["SectionHead"]),
        Paragraph(
            "Each tree learned its own splits. The same P38 feature row can therefore land in a high leaf in one tree and a zero leaf in another. The forest does not pick the most confident tree. It averages all 100.",
            styles["Body"],
        ),
        _table(rows, [28 * mm, 100 * mm, 40 * mm], styles),
        Spacer(1, 3 * mm),
        Callout(
            "The numbers inside a leaf are weighted training-row weights because this forest uses class_weight = balanced_subsample. They are not a count of dies."
        ),
    ]


def _average(trace: dict, styles) -> list:
    p38 = trace["trees"]["38"]
    p100 = trace["trees"]["100"]
    return [
        Paragraph("One hundred trees become one score", styles["SectionHead"]),
        Paragraph(
            "The forest probability is the arithmetic mean of the 100 class-1 probabilities. The sum below uses the full-precision tree outputs. A rounded table would not add back to this sum.",
            styles["Body"],
        ),
        EqBox(
            [
                "P38 = (tree 0 + tree 1 + ... + tree 99) / 100",
                f"     = {_n(p38['tree_probability_sum'], 10)} / 100",
                f"     = {_n(p38['mean'], 10)}",
                f"Forest predict_proba = {_n(p38['rf_probability'], 10)}",
                f"Difference            = {_n(p38['mean_minus_forest'], 12)}",
                "",
                "P38 rank = 1",
            ]
        ),
        Spacer(1, 3 * mm),
        EqBox(
            [
                "P100 = (tree 0 + tree 1 + ... + tree 99) / 100",
                f"      = {_n(p100['tree_probability_sum'], 10)} / 100",
                f"      = {_n(p100['mean'], 10)}",
                f"Forest predict_proba = {_n(p100['rf_probability'], 10)}",
                "",
                "P100 rank = 160",
                f"Trees with probability >= 0.5: {p100['count_at_least_half']} / 100",
            ]
        ),
        Spacer(1, 3 * mm),
        StackDiagram(["100 tree probabilities", "Average", "RF class-1 probability", "Rank among 200 patterns"]),
        Paragraph(
            f"P38 ranges from {_n(p38['min'], 6)} to {_n(p38['max'], 6)} across trees. The median tree is {_n(p38['median'], 6)}. "
            f"{p38['count_at_least_half']} trees are at or above 0.5. Every individual probability is in reports/phase12_tree_predictions.csv.",
            styles["Body"],
        ),
    ]


def _importance(trace: dict, styles) -> list:
    groups = trace["importance"]["groups"]
    bars = [
        ("Vector indicators", groups["vector"]),
        ("Frequency count + rate", groups["frequency"]),
        ("Lot features", groups["lot"]),
        ("Severity", groups["severity"]),
        ("pattern_id", groups["pattern_identity"]),
    ]
    strongest = trace["importance"]["rows"][0]
    return [
        Paragraph("Which features the trees use most", styles["SectionHead"]),
        Paragraph(
            "Feature importance says how much the forest used a column to separate training rows. A longer bar means the trees asked about that group more often or more effectively. It does not mean the feature causes a failure.",
            styles["Body"],
        ),
        BarChart(bars),
        Spacer(1, 3 * mm),
        Paragraph(
            f"The strongest single feature is {strongest['feature']}, with importance {_n(strongest['importance'], 6)}. "
            f"Lot features in this total are historical lot count ({_n(trace['importance']['historical_lot_count_only'], 6)}) "
            f"plus the two same-lot columns ({_n(trace['importance']['same_lot_only'], 6)}).",
            styles["Body"],
        ),
        Callout("Feature importance does not mean the feature causes the failure."),
    ]


def _execute(trace: dict, styles) -> list:
    return [
        Paragraph("The adaptive update starts when P38 is run", styles["SectionHead"]),
        Paragraph(
            "The forest ranking says to execute P38. On LOT_1/DIE_04 the stored compare channel for P38 is PASS, because fail_records is 0. The agent receives that PASS string only after P38 has been selected.",
            styles["Body"],
        ),
        Callout("The system does not look at the hidden structured label of P38. fail_records = 0 is read as PASS."),
        Spacer(1, 3 * mm),
        StackDiagram(["RF ranking", "P38 selected", "Execute P38", "Stored compare: PASS", "Naive Bayes"]),
    ]


def _introduce_nb(trace: dict, styles) -> list:
    worked = trace["worked_observation"]
    return [
        Paragraph("What Naive Bayes asks", styles["SectionHead"]),
        Paragraph(
            "Naive Bayes asks whether the observation just seen is more common on historical dies where a candidate pattern was a structured failure, or on historical dies where it was not.",
            styles["Body"],
        ),
        Paragraph(
            "The prior is the Random Forest probability, the belief before this observation. The likelihood is how common the observation is under one hypothesis. The likelihood ratio divides the structured likelihood by the other one. A ratio above 1 favors the structured hypothesis. Log-odds are the natural log of a probability's odds, log(p / (1 - p)). The log-likelihood ratio is the natural log of the likelihood ratio. Adding it to the prior log-odds is the update. The sigmoid turns the updated log-odds back into a probability between 0 and 1.",
            styles["Body"],
        ),
        Paragraph("The P110 hypothesis, from the 53 history dies", styles["SubHead"]),
        _table(
            [
                ["Count", "Value"],
                ["Dies where P110 is a structured failure", str(worked["structured_dies"])],
                ["Dies where P110 is not", str(worked["not_structured_dies"])],
                ["P38 PASS among the structured dies", str(worked["pass_among_structured"])],
                ["P38 PASS among the other dies", str(worked["pass_among_not_structured"])],
            ],
            [110 * mm, 40 * mm],
            styles,
        ),
        Spacer(1, 3 * mm),
        Callout("Candidate hypothesis: P110 is a structured failure. Evidence: P38 passed. The question is how strongly that PASS supports the hypothesis."),
    ]


def _calculation(trace: dict, styles) -> list:
    worked = trace["worked_observation"]
    return [
        Paragraph("The exact P110 calculation", styles["SectionHead"]),
        Paragraph(
            "Laplace smoothing adds one count to each side so a zero cannot force a probability of 0 or 1. With that smoothing, k events out of n dies become (k + 1) / (n + 2). The relationship table stores the same log-likelihood ratio this arithmetic produces.",
            styles["Body"],
        ),
        EqBox(
            [
                f"P110 RF prior = {_n(worked['prior_probability'], 10)}",
                f"Prior log-odds = logit(prior) = {_n(worked['prior_log_odds'], 10)}",
                "",
                "P(P38 PASS | P110 structured)",
                f"  = ({worked['pass_among_structured']} + 1) / ({worked['structured_dies']} + 2)",
                "  = 5 / 6",
                f"  = {_n(worked['p_observation_given_structured'], 10)}",
                "",
                "P(P38 PASS | P110 not structured)",
                f"  = ({worked['pass_among_not_structured']} + 1) / ({worked['not_structured_dies']} + 2)",
                "  = 20 / 51",
                f"  = {_n(worked['p_observation_given_not_structured'], 10)}",
                "",
                "Likelihood ratio = (5/6) / (20/51)",
                f"  = {_n(worked['likelihood_ratio'], 10)}",
                "",
                "Log evidence = ln(2.125)",
                f"  = {_n(worked['table_log_likelihood_ratio'], 10)}",
                "",
                "Updated log-odds",
                f"  = {_n(worked['prior_log_odds'], 10)} + {_n(worked['table_log_likelihood_ratio'], 10)}",
                f"  = {_n(worked['updated_log_odds'], 10)}",
                "",
                "Updated probability = sigmoid(updated log-odds)",
                f"  = {_n(worked['updated_probability'], 10)}",
            ]
        ),
    ]


def _why_p110(trace: dict, styles) -> list:
    worked = trace["worked_observation"]
    row = _focus_update(trace, 110)
    return [
        Paragraph("Why P110 becomes the next recommendation", styles["SectionHead"]),
        Paragraph(
            "The forest is not retrained. P110's Random Forest probability stays the prior. Naive Bayes adds the evidence from P38 PASS.",
            styles["Body"],
        ),
        _table(
            [
                ["", "Before P38 is observed", "After P38 PASS"],
                ["P110 probability", _n(worked["prior_probability"], 6), _n(worked["updated_probability"], 6)],
                ["P110 rank", str(row["rank_before"]), str(row["rank_after"])],
            ],
            [55 * mm, 55 * mm, 55 * mm],
            styles,
        ),
        Spacer(1, 3 * mm),
        StackDiagram(
            [
                f"RF prior  {_n(worked['prior_probability'], 6)}",
                f"NB evidence  +{_n(worked['table_log_likelihood_ratio'], 6)} log-odds",
                f"Updated probability  {_n(worked['updated_probability'], 6)}",
                "Rank 1 among the patterns still waiting",
            ]
        ),
        Spacer(1, 3 * mm),
        Callout(
            f"Deleting P38 from the old list would only move P110 from rank {row['rank_before']} to rank {row['rank_after_removal_only']}. "
            "The PASS evidence is what moves it from that rank 2 to rank 1. The new order is not the old list with P38 removed."
        ),
    ]


def _before_after(trace: dict, styles) -> list:
    wanted = (110, 176, 142, 18, 11)
    rows = [["Pattern", "Before", "LLR", "After", "Rank before", "After deletion", "Rank after"]]
    for pattern_id in wanted:
        row = _focus_update(trace, pattern_id)
        rows.append(
            [
                f"P{pattern_id}",
                _n(row["prior_probability"], 6),
                f"+{_n(row['log_likelihood_ratio'], 6)}",
                _n(row["updated_probability"], 6),
                str(row["rank_before"]),
                str(row["rank_after_removal_only"]),
                str(row["rank_after"]),
            ]
        )
    return [
        Paragraph("How five patterns move after P38 PASS", styles["SectionHead"]),
        Paragraph(
            "Rank before is the static forest rank. After deletion is where the pattern would sit if P38 were removed and no evidence were added. Rank after is the agent's rank among patterns that are still unexecuted. A smaller rank is closer to being run.",
            styles["Body"],
        ),
        _table(rows, [22 * mm, 24 * mm, 24 * mm, 24 * mm, 26 * mm, 28 * mm, 24 * mm], styles, font=8),
        Spacer(1, 3 * mm),
        Paragraph(
            "A positive log-likelihood ratio pushes a candidate up relative to patterns with a smaller ratio. A negative ratio pushes it down. A ratio near zero barely moves it. Every pattern in this table has a positive ratio, so each one moves up by more than the one place gained from deleting P38.",
            styles["Body"],
        ),
    ]


def _sequence(trace: dict, styles) -> list:
    sequence = trace["recommendation_sequence"]
    steps = ["Start: no observation", "Recommend P38"]
    for row in sequence:
        steps.append(f"P{row['executed_pattern']}  {row['observed_result']}")
        steps.append(f"Next: P{row['next_recommendation']}")
    table_rows = [["Step", "Executed", "Result", "What changes", "Next"]]
    table_rows.append(["0", "&mdash;", "&mdash;", "Random Forest prior only", "P38"])
    for row in sequence:
        table_rows.append(
            [
                str(row["step"]),
                f"P{row['executed_pattern']}",
                row["observed_result"],
                f"Naive Bayes adds P{row['executed_pattern']} evidence",
                f"P{row['next_recommendation']}",
            ]
        )
    observed = ", ".join(f"P{row['executed_pattern']} {row['observed_result']}" for row in sequence)
    return [
        Paragraph("The recommendation sequence on this die", styles["SectionHead"]),
        Paragraph(
            f"Every result below is the stored compare channel of the pattern just selected. The five observations are {observed}. "
            "Each of those patterns has fail_records of 0 on this die, so the channel returns PASS. Hidden structured labels are not read.",
            styles["Body"],
        ),
        StackDiagram(steps, height=11 * mm),
        Spacer(1, 3 * mm),
        _table(table_rows, [16 * mm, 28 * mm, 22 * mm, 72 * mm, 28 * mm], styles, font=8),
        Spacer(1, 3 * mm),
        Callout("The forest stays fixed during this sequence. The ranking changes because Naive Bayes evidence accumulates."),
    ]


def _architecture(styles) -> list:
    return [
        KeepTogether(
            [
                Paragraph("The whole path, in one picture", styles["SectionHead"]),
                StackDiagram(
            [
                "Historical dies",
                "Feature engineering, 30 numbers per pattern",
                "Random Forest, 100 trees",
                "RF prior scores",
                "Initial ranking",
                "Select the top unexecuted pattern",
                "Execute it on the current die",
                "PASS or FAIL from fail_records",
                "Naive Bayes likelihood update",
                "Updated log-odds",
                "Updated probability",
                "Updated ranking",
                "Next pattern, then repeat",
                    ],
                    height=11 * mm,
                ),
            ]
        )
    ]


def _not_doing(styles) -> list:
    return [
        Paragraph("What this system is not doing", styles["SectionHead"]),
        Paragraph("Random Forest is not:", styles["SubHead"]),
        _bullets(
            [
                "simply counting historical failures",
                "looking at future results from the current die",
                "retraining after every pattern",
                "proving a physical cause",
                "guaranteeing that a pattern will fail",
            ],
            styles,
        ),
        Paragraph("Naive Bayes is not:", styles["SubHead"]),
        _bullets(
            [
                "seeing hidden future labels",
                "retraining the Random Forest",
                "proving a physical cause",
                "treating every compare record as its own separate piece of evidence",
            ],
            styles,
        ),
        Callout("The observation is reduced to one bit. fail_records = 0 becomes PASS. fail_records greater than 0 becomes FAIL."),
    ]


def _adaptive(styles) -> list:
    return [
        Paragraph("Why this is an adaptive agent", styles["SectionHead"]),
        Paragraph("A static model would stop after the forest ranking and then walk a fixed list. This agent does not.", styles["Body"]),
        _table(
            [
                ["Static model", "Adaptive agent"],
                ["Historical data, then the forest", "Historical data, then the forest"],
                ["One fixed ranking", "An initial ranking only"],
                ["Run the list in that order", "Run the current top pattern"],
                ["No use of the new result", "Observe PASS or FAIL"],
                ["The next pattern was already decided", "Update, re-rank, and choose again"],
            ],
            [80 * mm, 80 * mm],
            styles,
        ),
        Spacer(1, 3 * mm),
        Callout("The next recommendation depends on what the agent has already observed."),
    ]


def _takeaway(trace: dict, styles) -> list:
    worked = trace["worked_observation"]
    p38 = trace["trees"]["38"]["rf_probability"]
    return [
        Paragraph("The decision, in one place", styles["SectionHead"]),
        MetricStrip(
            [
                ("Random Forest", "Initial belief"),
                ("Naive Bayes", "Evidence update"),
                ("Adaptive agent", "Next pattern"),
            ]
        ),
        Spacer(1, 4 * mm),
        Paragraph(
            f"For LOT_1 / DIE_04, P38 was ranked 1 because the 100-tree average was {_n(p38, 10)}.",
            styles["Body"],
        ),
        Paragraph(
            f"After P38 PASS, Naive Bayes added +{_n(worked['table_log_likelihood_ratio'], 10)} log-odds of evidence for P110.",
            styles["Body"],
        ),
        Paragraph(
            f"P110 moved from rank 3 to rank 1. Its updated probability is {_n(worked['updated_probability'], 10)}.",
            styles["Body"],
        ),
        Callout("The agent therefore recommended P110 next."),
    ]


def _notes(trace: dict, styles) -> list:
    model = trace["model"]
    worked = trace["worked_observation"]
    return [
        Paragraph("Technical notes from this fit", styles["SectionHead"]),
        _bullets(
            [
                f"Random Forest: {model['n_estimators']} trees, max depth {model['max_depth']}, minimum samples per leaf {model['min_samples_leaf']}.",
                f"class_weight = {model['class_weight']}. random_state = {model['random_state']}. Missing values use a {model['imputer']} imputer.",
                f"The current die is held out. History size = {trace['n_history_dies']} dies. Candidate patterns = {trace['n_patterns']}. Features = {trace['n_features']}.",
                "Naive Bayes conditional counts come from those historical dies only.",
                f"Laplace smoothing uses alpha = {_n(worked['laplace_alpha'], 0)}.",
                "The update is prior log-odds plus the log-likelihood ratio. The displayed probability is the sigmoid of that sum.",
                f"The logit clips probabilities into [{_n(worked['probability_clip'], 4)}, {1 - worked['probability_clip']:.4f}] before the log. P110's prior is well inside that interval.",
                "No hidden future result is shown to the recommender, and the forest is not retrained during the online sequence.",
                "This document is an explanation of the saved LOT_1 / DIE_04 trace. It is not a new benchmark and it does not change the production policy.",
            ],
            styles,
        ),
    ]


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "CoverKicker": ParagraphStyle("CoverKicker", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=TEAL, alignment=TA_CENTER, tracking=0.6),
        "CoverTitle": ParagraphStyle("CoverTitle", fontName="Helvetica-Bold", fontSize=22, leading=28, textColor=NAVY, alignment=TA_CENTER),
        "CoverCase": ParagraphStyle("CoverCase", fontName="Helvetica", fontSize=13, leading=17, textColor=BLUE, alignment=TA_CENTER),
        "CoverFoot": ParagraphStyle("CoverFoot", fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=NAVY, alignment=TA_CENTER),
        "ContentsTitle": ParagraphStyle("ContentsTitle", fontName="Helvetica-Bold", fontSize=16, leading=20, textColor=NAVY, spaceBefore=0, spaceAfter=6),
        "SectionHead": ParagraphStyle("SectionHead", fontName="Helvetica-Bold", fontSize=16, leading=20, textColor=NAVY, spaceBefore=2, spaceAfter=6),
        "Bullet": ParagraphStyle("Bullet", fontName="Helvetica", fontSize=10, leading=13, textColor=INK, leftIndent=16, bulletIndent=4, spaceAfter=2),
        "SubHead": ParagraphStyle("SubHead", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=BLUE, spaceBefore=6, spaceAfter=2),
        "Body": ParagraphStyle("Body", fontName="Helvetica", fontSize=10, leading=14, textColor=INK, spaceAfter=6, alignment=TA_LEFT),
        "Tight": ParagraphStyle("Tight", fontName="Helvetica", fontSize=8.5, leading=11, textColor=INK, spaceAfter=1),
        "TOCEntry": ParagraphStyle("TOCEntry", fontName="Helvetica", fontSize=11, leading=16, textColor=INK, leftIndent=4),
    }


def _table(rows: list[list[str]], widths: list[float], styles, font: int = 8, header: bool = True) -> Table:
    wrapped = []
    head = ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=font, leading=font + 2, textColor=white)
    cell = ParagraphStyle("td", fontName="Helvetica", fontSize=font, leading=font + 2, textColor=INK)
    mono = ParagraphStyle("tdm", fontName="Courier", fontSize=max(6.5, font - 1), leading=font + 1, textColor=INK)
    for r_index, row in enumerate(rows):
        wrapped.append(
            [
                Paragraph(str(value), head if header and r_index == 0 else (mono if header and r_index and c_index == 0 and len(str(value)) > 18 else cell))
                for c_index, value in enumerate(row)
            ]
        )
    commands = [
        ("BACKGROUND", (0, 0), (-1, -1), white),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [white, ROW]),
        ("GRID", (0, 0), (-1, -1), 0.3, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        commands = [
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), white),
            ("BACKGROUND", (0, 1), (-1, -1), white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, ROW]),
            *commands[2:],
        ]
    table = Table(wrapped, colWidths=widths, repeatRows=1 if header else 0)
    table.setStyle(TableStyle(commands))
    return table


def _bullets(items: list[str], styles) -> KeepTogether:
    mark = '<font face="ZapfDingbats" size="8">l</font>&nbsp;&nbsp;'
    return KeepTogether([Paragraph(f"{mark}{item}", styles["Bullet"]) for item in items])


class StackDiagram(Flowable):
    def __init__(self, steps: list[str], height: float = 13 * mm) -> None:
        super().__init__()
        self.steps = steps
        self.box_h = height
        self.gap = 5.5 * mm

    def wrap(self, aw, ah):
        self.width = aw
        self.height = len(self.steps) * self.box_h + (len(self.steps) - 1) * self.gap
        return aw, self.height

    def draw(self) -> None:
        y = self.height
        inset = 8 * mm
        for index, text in enumerate(self.steps):
            y -= self.box_h
            self.canv.setFillColor(PALE if index % 2 == 0 else white)
            self.canv.setStrokeColor(BLUE)
            self.canv.roundRect(inset, y, self.width - 2 * inset, self.box_h, 3, fill=1, stroke=1)
            self.canv.setFillColor(NAVY)
            self.canv.setFont("Helvetica", 8 if len(text) > 70 else 9)
            self._draw_centered(text, self.width / 2, y + self.box_h / 2 - 3)
            if index < len(self.steps) - 1:
                mid = self.width / 2
                tip = y - self.gap + 1.2 * mm
                self.canv.setStrokeColor(TEAL)
                self.canv.setFillColor(TEAL)
                self.canv.setLineWidth(1)
                self.canv.line(mid, y, mid, tip + 1.5 * mm)
                path = self.canv.beginPath()
                path.moveTo(mid, tip)
                path.lineTo(mid - 1.6 * mm, tip + 2.2 * mm)
                path.lineTo(mid + 1.6 * mm, tip + 2.2 * mm)
                path.close()
                self.canv.drawPath(path, fill=1, stroke=0)

    def _draw_centered(self, text: str, x: float, y: float) -> None:
        lines = text.split("\n")
        start = y + (len(lines) - 1) * 4.5
        for offset, line in enumerate(lines):
            self.canv.drawCentredString(x, start - offset * 9, line)


class ForestDiagram(Flowable):
    def wrap(self, aw, ah):
        self.width = aw
        self.height = 58 * mm
        return aw, self.height

    def draw(self) -> None:
        boxes = [
            (self.width / 2, 48 * mm, "Random Forest"),
            (self.width * 0.18, 30 * mm, "Tree 0"),
            (self.width * 0.50, 30 * mm, "Tree 32"),
            (self.width * 0.82, 30 * mm, "Tree 99"),
            (self.width / 2, 12 * mm, "Average of all 100"),
            (self.width / 2, 2 * mm, "RF class-1 probability"),
        ]
        self.canv.setStrokeColor(BLUE)
        self.canv.setFillColor(TEAL)
        top = (self.width / 2, 46 * mm)
        for x in (self.width * 0.18, self.width * 0.50, self.width * 0.82):
            self.canv.line(top[0], top[1], x, 38 * mm)
            self.canv.line(x, 26 * mm, self.width / 2, 20 * mm)
        self.canv.line(self.width / 2, 14 * mm, self.width / 2, 10 * mm)
        for x, y, label in boxes:
            self._box(x, y, label)

    def _box(self, x: float, y: float, label: str) -> None:
        w = 42 * mm
        h = 8 * mm
        self.canv.setFillColor(PALE)
        self.canv.setStrokeColor(NAVY)
        self.canv.roundRect(x - w / 2, y, w, h, 3, fill=1, stroke=1)
        self.canv.setFillColor(NAVY)
        self.canv.setFont("Helvetica", 8)
        self.canv.drawCentredString(x, y + 2.6 * mm, label)


class Callout(Flowable):
    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = text
        self.style = ParagraphStyle("call", fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=NAVY)

    def wrap(self, aw, ah):
        self.width = aw
        self.paragraph = Paragraph(self.text, self.style)
        _, height = self.paragraph.wrap(aw - 8 * mm, ah)
        self.height = height + 6 * mm
        return aw, self.height

    def draw(self) -> None:
        self.canv.setFillColor(CALLOUT)
        self.canv.setStrokeColor(BLUE)
        self.canv.roundRect(0, 0, self.width, self.height, 4, fill=1, stroke=1)
        self.canv.setFillColor(GOLD)
        self.canv.rect(0, 0, 2 * mm, self.height, fill=1, stroke=0)
        self.paragraph.drawOn(self.canv, 5 * mm, 3 * mm)


class EqBox(Flowable):
    def __init__(self, lines: list[str]) -> None:
        super().__init__()
        self.lines = lines

    def wrap(self, aw, ah):
        self.width = aw
        self.height = 6 * mm + len(self.lines) * 4.4 * mm
        return aw, self.height

    def draw(self) -> None:
        self.canv.setFillColor(WARM)
        self.canv.setStrokeColor(GOLD)
        self.canv.roundRect(0, 0, self.width, self.height, 4, fill=1, stroke=1)
        self.canv.setFillColor(INK)
        self.canv.setFont("Courier", 8.5)
        y = self.height - 5 * mm
        for line in self.lines:
            self.canv.drawString(4 * mm, y, line)
            y -= 4.4 * mm


class MetricStrip(Flowable):
    def __init__(self, pairs: list[tuple[str, str]]) -> None:
        super().__init__()
        self.pairs = pairs

    def wrap(self, aw, ah):
        self.width = aw
        self.height = 18 * mm
        return aw, self.height

    def draw(self) -> None:
        gap = 2 * mm
        width = (self.width - gap * (len(self.pairs) - 1)) / len(self.pairs)
        for index, (label, value) in enumerate(self.pairs):
            x = index * (width + gap)
            self.canv.setFillColor(NAVY)
            self.canv.roundRect(x, 0, width, self.height, 3, fill=1, stroke=0)
            self.canv.setFillColor(GOLD)
            self.canv.setFont("Helvetica", 7)
            self.canv.drawCentredString(x + width / 2, 11 * mm, label)
            self.canv.setFillColor(white)
            self.canv.setFont("Helvetica-Bold", 8 if len(value) > 14 else 9)
            self.canv.drawCentredString(x + width / 2, 4.5 * mm, value)


class BarChart(Flowable):
    def __init__(self, rows: list[tuple[str, float]]) -> None:
        super().__init__()
        self.rows = rows

    def wrap(self, aw, ah):
        self.width = aw
        self.height = len(self.rows) * 12 * mm
        return aw, self.height

    def draw(self) -> None:
        maximum = max(value for _label, value in self.rows)
        label_w = 52 * mm
        value_w = 22 * mm
        bar_room = self.width - label_w - value_w
        for index, (label, value) in enumerate(self.rows):
            y = self.height - (index + 1) * 12 * mm + 3 * mm
            self.canv.setFillColor(INK)
            self.canv.setFont("Helvetica", 8)
            self.canv.drawRightString(label_w - 2 * mm, y + 1.5 * mm, label)
            self.canv.setFillColor(PALE)
            self.canv.roundRect(label_w, y, bar_room, 6 * mm, 2, fill=1, stroke=0)
            self.canv.setFillColor(BLUE if index else TEAL)
            self.canv.roundRect(label_w, y, max(2, bar_room * value / maximum), 6 * mm, 2, fill=1, stroke=0)
            self.canv.setFillColor(NAVY)
            self.canv.setFont("Courier", 8)
            self.canv.drawString(label_w + bar_room + 2 * mm, y + 1.5 * mm, f"{value:.6f}")


def _require_trace(trace: dict) -> None:
    if (trace["lot_id"], trace["die_id"]) != ("LOT_1", "DIE_04"):
        raise RuntimeError("trace is not LOT_1/DIE_04")
    if trace["n_history_dies"] != 53 or trace["n_patterns"] != 200 or trace["n_features"] != 30:
        raise RuntimeError("trace shape is not 53 dies, 200 patterns, 30 features")
    reproduction = trace["reproduction"]
    if reproduction["p38_rank"] != 1 or abs(reproduction["p38_probability"] - 0.5735525488814317) > 1e-6:
        raise RuntimeError("P38 reproduction does not match the trace contract")
    if reproduction["p100_rank"] != 160 or abs(reproduction["p100_probability"] - 0.2661142735418484) > 1e-6:
        raise RuntimeError("P100 reproduction does not match the trace contract")
    if reproduction["p38_trees_at_least_half"] != 77:
        raise RuntimeError("P38 tree count is not 77")
    worked = trace["worked_observation"]
    if abs(worked["likelihood_ratio"] - 2.125) > 1e-9:
        raise RuntimeError("P110 likelihood ratio is not 2.125")
    if abs(worked["updated_probability"] - 0.721452197840353) > 1e-9:
        raise RuntimeError("P110 updated probability does not match the trace")
    first = trace["recommendation_sequence"][0]
    if first["executed_pattern"] != 38 or first["next_recommendation"] != 110 or first["observed_result"] != "PASS":
        raise RuntimeError("the first adaptive step is not P38 PASS then P110")
    if trace["stored_p38_compare"] != "PASS":
        raise RuntimeError("stored P38 compare is not PASS")
    path = _path(trace, 38, 28)
    if path["steps"][0]["feature"] != "historical_structured_lot_count":
        raise RuntimeError("tree 28 does not start at the recorded feature")
    if abs(path["leaf"]["class_1_probability"] - 0.9215052704859817) > 1e-9:
        raise RuntimeError("tree 28 leaf probability changed")


def _focus(trace: dict, pattern_id: int) -> dict:
    return next(row for row in trace["focus_features"] if row["pattern_id"] == pattern_id)


def _focus_update(trace: dict, pattern_id: int) -> dict:
    return next(row for row in trace["recommendation_sequence"][0]["focus"] if row["candidate_pattern"] == pattern_id)


def _path(trace: dict, pattern_id: int, tree_index: int) -> dict:
    paths = trace["rf"]["patterns"][f"P{pattern_id}"]["tree_paths"]
    return next(item for item in paths if item["tree_index"] == tree_index)


def _shap_sentence(trace: dict) -> str:
    shap = trace.get("shap") or {}
    if not shap.get("available"):
        return "Local feature contributions were not available in this trace. The rank gap itself is the measured result."
    by_pattern = {row["pattern_id"]: row["top"][:3] for row in shap["patterns"]}

    def brief(pattern_id: int) -> str:
        parts = [f"{item['feature']} ({item['shap_contribution']:+.4f})" for item in by_pattern[pattern_id]]
        return ", ".join(parts)

    return (
        "On this same fit, the largest local contributions for P38 are "
        f"{brief(38)}. For P100 they are {brief(100)}. "
        "A contribution says how this row moved the model output. It is not a physical cause."
    )


def _cell(value: float, name: str) -> str:
    if name == "pattern_id" or name.endswith("_count") or name.startswith("hist_vector_"):
        if abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
    return f"{value:.6f}"


def _n(value: float, digits: int) -> str:
    return f"{float(value):.{digits}f}"


def _page_count(path: Path) -> int:
    data = path.read_bytes()
    if not data.startswith(b"%PDF"):
        raise RuntimeError("file is not a PDF")
    return data.count(b"/Type /Page\n") + data.count(b"/Type /Page ")


def _fingerprint(root: Path) -> dict[str, str]:
    paths: list[Path] = []
    import sys

    src = str(root / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from ml.dataset_paths import hash_raw_sidecar

    for folder in ("data/synthetic", "data/processed", "data/features", "models"):
        base = root / folder
        if base.exists():
            paths.extend(item for item in base.rglob("*") if item.is_file())
    reports = root / "reports"
    for pattern in ("phase5_*", "phase7_*", "scoring_correction_*", "phase9_*", "phase10_*", "phase11_*", "phase12_*"):
        paths.extend(reports.glob(pattern))
    for relative in (
        "docs/PHASE9_API_ARCHITECTURE.md",
        "docs/PHASE9_POLICY_SELECTION.md",
        "docs/PHASE10_END_TO_END_VALIDATION.md",
        "docs/PHASE10_RF_EXPLAINABILITY_AUDIT.md",
        "docs/PHASE11_HYBRID_POLICY_EVALUATION.md",
        "docs/PHASE12_END_TO_END_DECISION_TRACE.md",
        "src/recommendation/recommender.py",
        "src/recommendation/adaptive_engine.py",
        "src/recommendation/phase4_engine.py",
        "src/recommendation/phase4_relationships.py",
        "src/recommendation/policies.py",
        "src/recommendation/frequency_policy.py",
        "src/api/dashboard.py",
        "src/api/app.py",
        "src/api/sessions.py",
        "src/api/schemas.py",
    ):
        paths.append(root / relative)
    digest = hash_raw_sidecar(root)
    for path in paths:
        if path.is_file() and path.resolve() != PDF_PATH.resolve():
            digest[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


if __name__ == "__main__":
    main()
