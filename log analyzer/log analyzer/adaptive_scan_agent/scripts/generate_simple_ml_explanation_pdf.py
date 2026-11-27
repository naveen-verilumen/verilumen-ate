"""Build a short teaching PDF from the saved Phase 12 decision trace.

Reads reports/phase12_decision_trace.json. Does not refit the forest and
does not write any other project artifact.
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
    Frame,
    BaseDocTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import Flowable

ROOT = Path(__file__).resolve().parents[1]
TRACE_PATH = ROOT / "reports" / "phase12_decision_trace.json"
PDF_PATH = ROOT / "reports" / "ADAPTIVE_SCAN_RF_NAIVE_BAYES_SIMPLE_EXPLANATION.pdf"

NAVY = Color(0.102, 0.220, 0.345)
BLUE = Color(0.145, 0.337, 0.510)
TEAL = Color(0.071, 0.412, 0.400)
INK = Color(0.133, 0.173, 0.200)
MUTED = Color(0.345, 0.404, 0.447)
PALE = Color(0.933, 0.953, 0.973)
WARM = Color(0.992, 0.945, 0.878)
CALLOUT = Color(0.902, 0.945, 0.965)
GOLD = Color(0.769, 0.612, 0.290)
LINE = Color(0.780, 0.824, 0.855)
GREEN = Color(0.216, 0.478, 0.365)

PAGE_W, PAGE_H = A4
LEFT = 14 * mm
RIGHT = 14 * mm
TOP = 12 * mm
BOTTOM = 13 * mm


def main() -> None:
    before = _fingerprint(ROOT)
    trace = json.loads(TRACE_PATH.read_text(encoding="utf-8"))
    facts = _facts(trace)
    doc = _document()
    doc.build(_story(facts))
    after = _fingerprint(ROOT)
    after.pop(PDF_PATH.relative_to(ROOT).as_posix(), None)
    if before != after:
        raise SystemExit("Generating the PDF changed a protected file.")
    if not PDF_PATH.is_file() or PDF_PATH.stat().st_size < 1000:
        raise SystemExit("The PDF was not written.")
    raw = PDF_PATH.read_bytes()
    if not raw.startswith(b"%PDF"):
        raise SystemExit("The output is not a PDF.")
    pages = _page_count(PDF_PATH)
    if pages != 6:
        raise SystemExit(f"Expected 5 pages, found {pages}.")
    print(f"wrote {PDF_PATH} pages {pages} bytes {PDF_PATH.stat().st_size}", flush=True)


def _facts(trace: dict) -> dict:
    p38 = _focus(trace, 38)
    p100 = _focus(trace, 100)
    trees38 = trace["trees"]["38"]
    trees100 = trace["trees"]["100"]
    worked = trace["worked_observation"]
    focus = _nb_focus(trace, 110)
    if trace["lot_id"] != "LOT_1" or trace["die_id"] != "DIE_04":
        raise RuntimeError("This explanation is for LOT_1 / DIE_04 only.")
    if int(p38["historical_count"]) != 3 or int(p100["historical_count"]) != 5:
        raise RuntimeError("Historical failure counts do not match the trace.")
    if int(trees38["count_at_least_half"]) != 77:
        raise RuntimeError("P38 tree count at or above 0.5 is not 77.")
    if int(trace["model"]["n_estimators"]) != 100:
        raise RuntimeError("The forest does not have 100 trees.")
    if abs(float(worked["likelihood_ratio"]) - 2.125) > 1e-12:
        raise RuntimeError("The P110 likelihood ratio is not 2.125.")
    if int(focus["rank_before"]) != 3 or int(focus["rank_after_removal_only"]) != 2 or int(focus["rank_after"]) != 1:
        raise RuntimeError("P110 ranks are not 3, 2, and 1.")
    grouped = [name for names in trace["feature_groups"].values() for name in names]
    if grouped != list(trace["feature_names"]) or len(grouped) != 30:
        raise RuntimeError("The 30 model features do not match the saved feature groups.")
    if int(p38["rank"]) != 1 or int(p100["rank"]) != 160:
        raise RuntimeError("P38 and P100 ranks are not 1 and 160.")
    if trace["stored_p38_compare"] != "PASS" or int(trace["recommendation_sequence"][0]["next_recommendation"]) != 110:
        raise RuntimeError("The first observation is not P38 PASS leading to P110.")
    return {
        "dies": int(trace["n_history_dies"]),
        "patterns": int(trace["n_patterns"]),
        "features": int(trace["n_features"]),
        "trees": int(trace["model"]["n_estimators"]),
        "p38_count": int(p38["historical_count"]),
        "p100_count": int(p100["historical_count"]),
        "p38_rate": float(p38["historical_rate"]),
        "p100_rate": float(p100["historical_rate"]),
        "p38_rank": int(p38["rank"]),
        "p100_rank": int(p100["rank"]),
        "p38_score": float(trees38["rf_probability"]),
        "p100_score": float(trees100["rf_probability"]),
        "p38_half": int(trees38["count_at_least_half"]),
        "feature_names": list(trace["feature_names"]),
        "feature_groups": {key: list(value) for key, value in trace["feature_groups"].items()},
        "structured": int(worked["structured_dies"]),
        "not_structured": int(worked["not_structured_dies"]),
        "pass_structured": int(worked["pass_among_structured"]),
        "pass_other": int(worked["pass_among_not_structured"]),
        "p_structured": float(worked["p_observation_given_structured"]),
        "p_other": float(worked["p_observation_given_not_structured"]),
        "ratio": float(worked["likelihood_ratio"]),
        "before": float(focus["displayed_score_before"]),
        "after": float(focus["displayed_score_after"]),
        "rank_before": int(focus["rank_before"]),
        "rank_removed": int(focus["rank_after_removal_only"]),
        "rank_after": int(focus["rank_after"]),
    }


def _story(facts: dict) -> list:
    styles = _styles()
    width = PAGE_W - LEFT - RIGHT
    story = []
    story.extend(_page_workflow(facts, styles, width))
    story.append(PageBreak())
    story.extend(_page_forest(facts, styles, width))
    story.append(PageBreak())
    story.extend(_page_features(facts, styles, width))
    story.append(PageBreak())
    story.extend(_page_compare(facts, styles, width))
    story.append(PageBreak())
    story.extend(_page_bayes(facts, styles, width))
    story.append(PageBreak())
    story.extend(_page_result(facts, styles, width))
    return story


def _page_workflow(facts: dict, styles, width: float) -> list:
    return [
        Paragraph("How Our Adaptive Scan Pattern Recommendation Works", styles["Title"]),
        Paragraph("Random Forest + Naive Bayes &mdash; Simple End-to-End Explanation", styles["Subtitle"]),
        Paragraph("Case study: LOT_1 / DIE_04", styles["Case"]),
        Spacer(1, 3 * mm),
        Paragraph(
            f"We have {facts['patterns']} scan patterns. Which pattern should we run first, second, third, and so on?",
            styles["Lead"],
        ),
        ArrowStack(
            [
                ("HISTORICAL DATA", PALE),
                ("FEATURE ENGINEERING", PALE),
                ("RANDOM FOREST", PALE),
                ("INITIAL PATTERN RANKING", PALE),
                ("SELECT BEST PATTERN", white),
                ("RUN ON CURRENT DIE", white),
                ("PASS / FAIL", white),
                ("NAIVE BAYES", WARM),
                ("UPDATE SCORES", WARM),
                ("RE-RANK PATTERNS", WARM),
                ("SELECT NEXT PATTERN", WARM),
                ("REPEAT", WARM),
            ],
            box_h=6.6 * mm,
            gap=2.15 * mm,
        ),
        Spacer(1, 2.5 * mm),
        Paragraph("<b>Random Forest.</b> Creates the starting belief for every pattern.", styles["One"]),
        Paragraph("<b>Naive Bayes.</b> Uses the result we just observed to update the belief.", styles["One"]),
        Paragraph("<b>Adaptive agent.</b> Chooses the highest-ranked pattern that has not been executed.", styles["One"]),
        Spacer(1, 2 * mm),
        _callout(
            "Random Forest decides where to start. Naive Bayes decides how the ranking should change after we learn something from the current die.",
            styles,
            width,
        ),
    ]


def _page_forest(facts: dict, styles, width: float) -> list:
    score = _n(facts["p38_score"], 10)
    return [
        _banner("Before testing the current die", PALE, NAVY),
        Spacer(1, 2 * mm),
        Paragraph("1. Random Forest &mdash; How P38 Gets Its Initial Score", styles["Head"]),
        P38ScoreFlow(score),
        Spacer(1, 2 * mm),
        Paragraph(
            "P38 provides 30 input features to the Random Forest. The next page names each feature and says what it measures.",
            styles["BodyTight"],
        ),
        Paragraph(
            "Each of the 100 decision trees produces a class-1 probability, and the Random Forest averages those 100 probabilities.",
            styles["BodyTight"],
        ),
        Paragraph(
            f"For P38, the average is {score}, making it the highest-ranked pattern and therefore the first recommendation.",
            styles["BodyTight"],
        ),
        _metric_table(
            [
                ("Historical structured failures", f"{facts['p38_count']} / {facts['dies']}"),
                ("Historical rate", _n(facts["p38_rate"], 6)),
                ("Random Forest probability", score),
                ("Rank", f"#{facts['p38_rank']}"),
                ("Trees with probability &ge; 0.5", f"{facts['p38_half']} / {facts['trees']}"),
            ],
            width,
        ),
        Spacer(1, 2 * mm),
        _callout(
            f"Important: {score} is the Random Forest model probability, not P38's historical failure rate. "
            f"P38's historical structured-failure rate is {facts['p38_count']}/{facts['dies']} = {_pct(facts['p38_rate'])}.",
            styles,
            width,
        ),
    ]


def _page_features(facts: dict, styles, width: float) -> list:
    dies = facts["dies"]
    blurbs = {
        "pattern_id": "The pattern number, from 1 to 200.",
        "historical_structured_failure_count": f"How many of the {dies} history dies had this pattern as a structured failure.",
        "historical_structured_failure_rate": f"That count divided by {dies}.",
        "historical_structured_lot_count": "How many distinct history lots contain at least one structured failure on this pattern.",
        "historical_mean_fail_records_on_structured_hits": "Average fail-record count on history dies where this pattern was a structured failure.",
        "same_lot_historical_structured_failure_count": "Structured-failure count using only the other dies from the same lot, LOT_1.",
        "same_lot_historical_structured_failure_rate": "That same-lot count divided by the number of same-lot history dies.",
    }
    sections = [
        ("1. Pattern information", facts["feature_groups"]["pattern_identity"]),
        ("2. Historical failure frequency", facts["feature_groups"]["frequency"]),
        ("3. Lot information", facts["feature_groups"]["historical_lot"]),
        ("4. Severity", facts["feature_groups"]["severity"]),
        ("5. Vector indicators", facts["feature_groups"]["vector"]),
        ("6. Same-lot information", facts["feature_groups"]["same_lot"]),
    ]
    story = [
        _banner("Before testing the current die", PALE, NAVY),
        Spacer(1, 2 * mm),
        Paragraph("The 30 input features", styles["Head"]),
        Paragraph(
            "Each pattern, including P38, is described by these 30 numbers. They are computed from the 53 historical dies. The current die's own result is not one of them.",
            styles["Body"],
        ),
    ]
    name_style = ParagraphStyle("feat", fontName="Courier", fontSize=7.5, leading=9.5, textColor=NAVY)
    text_style = ParagraphStyle("featd", fontName="Helvetica", fontSize=8.5, leading=11, textColor=INK)
    for title, names in sections:
        story.append(Paragraph(title, styles["SubHead"]))
        if names and str(names[0]).startswith("hist_vector_"):
            story.append(
                Paragraph(
                    "Each name below is 1 when that log-vector id appears on a historical structured hit for the pattern, and 0 otherwise. These are log vector ids, not a scan-chain measurement.",
                    styles["BodyTight"],
                )
            )
            cells = list(names)
            while len(cells) % 3:
                cells.append("")
            grid = [cells[index : index + 3] for index in range(0, len(cells), 3)]
            wrapped = [[Paragraph(cell, name_style) if cell else "" for cell in row] for row in grid]
            table = Table(wrapped, colWidths=[width / 3.0] * 3)
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), PALE),
                        ("BOX", (0, 0), (-1, -1), 0.4, LINE),
                        ("INNERGRID", (0, 0), (-1, -1), 0.3, LINE),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                        ("TOPPADDING", (0, 0), (-1, -1), 2),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                    ]
                )
            )
            story.append(table)
            continue
        rows = [[Paragraph(name, name_style), Paragraph(blurbs[name], text_style)] for name in names]
        table = Table(rows, colWidths=[78 * mm, width - 78 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), white),
                    ("ROWBACKGROUNDS", (0, 0), (-1, -1), [white, PALE]),
                    ("BOX", (0, 0), (-1, -1), 0.4, LINE),
                    ("LINEBELOW", (0, 0), (-1, -2), 0.3, LINE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.append(table)
    return story


def _page_compare(facts: dict, styles, width: float) -> list:
    return [
        _banner("Before testing the current die", PALE, NAVY),
        Spacer(1, 3 * mm),
        Paragraph("P38 compared with P100", styles["Head"]),
        Paragraph(
            "The same forest scores every pattern. Historical failure frequency and the model probability are different numbers.",
            styles["Body"],
        ),
        _table(
            [
                ["", "P38", "P100"],
                ["Historical failures", f"{facts['p38_count']}/{facts['dies']}", f"{facts['p100_count']}/{facts['dies']}"],
                ["Historical rate", _pct(facts["p38_rate"]), _pct(facts["p100_rate"])],
                ["RF probability", _n(facts["p38_score"], 4), _n(facts["p100_score"], 4)],
                ["Rank", f"#{facts['p38_rank']}", f"#{facts['p100_rank']}"],
            ],
            [62 * mm, 50 * mm, 50 * mm],
        ),
        Spacer(1, 3 * mm),
        Paragraph(
            "P100 has a higher historical failure rate than P38, but the Random Forest does not rank patterns using failure frequency alone. It considers the combination of its input features, so P38 receives the higher model probability.",
            styles["Body"],
        ),
        Spacer(1, 8 * mm),
        Paragraph("At this stage, the model has only used historical information. The current die has not yet been observed.", styles["Body"]),
        _callout(
            "Next: P38 is executed on the current die. Its PASS/FAIL result becomes new evidence for the Naive Bayes layer.",
            styles,
            width,
        ),
    ]


def _page_bayes(facts: dict, styles, width: float) -> list:
    structured_pct = round(100 * facts["pass_structured"] / facts["structured"])
    other_pct = round(100 * facts["pass_other"] / facts["not_structured"])
    return [
        _banner("After we observe the current die", WARM, Color(0.45, 0.28, 0.08)),
        Spacer(1, 2.5 * mm),
        Paragraph("3. Naive Bayes &mdash; Learning From What Just Happened", styles["Head"]),
        Paragraph("After Random Forest chooses P38, we actually run P38 on the current die.", styles["Body"]),
        ArrowStack(
            [
                ("P38", PALE),
                ("RUN", white),
                ("PASS", WARM),
            ],
            box_h=8 * mm,
            gap=2.4 * mm,
        ),
        Paragraph("Now what?", styles["Ask"]),
        Paragraph(
            "Naive Bayes looks at historical dies and asks whether this observation is more common when another candidate pattern was a structured failure, or when it was not.",
            styles["Body"],
        ),
        Paragraph(
            f"History has {facts['dies']} dies. P110 was a structured failure on {facts['structured']} of them, and not a structured failure on {facts['not_structured']}.",
            styles["Body"],
        ),
        Paragraph(
            f"Among those {facts['structured']} structured dies, P38 passed {facts['pass_structured']} times. Among the other {facts['not_structured']} dies, P38 passed {facts['pass_other']} times.",
            styles["Body"],
        ),
        EvidenceSplit(
            structured_dies=facts["structured"],
            other_dies=facts["not_structured"],
            structured_pass=facts["pass_structured"],
            other_pass=facts["pass_other"],
            structured_pct=structured_pct,
            other_pct=other_pct,
        ),
        Paragraph("P38 PASS happened much more often in historical cases where P110 was a structured failure.", styles["Body"]),
        Paragraph("P38 PASS is evidence supporting P110.", styles["Body"]),
        Paragraph("The observation is historically associated with the hypothesis.", styles["Body"]),
        ArrowStack(
            [
                (f"Starting score {_n(facts['before'], 6)}", PALE),
                ("P38 PASS", WARM),
                ("Historical evidence supports P110", WARM),
                (f"P110 score {_n(facts['after'], 6)}", GREEN_PALE),
            ],
            box_h=7.4 * mm,
            gap=2.2 * mm,
        ),
    ]


def _page_result(facts: dict, styles, width: float) -> list:
    left = "<br/>".join(
        [
            "<b>P(P38 PASS | P110 structured)</b>",
            "= (4 + 1) / (4 + 2)",
            "= 5/6",
            f"= {_n(facts['p_structured'], 4)}",
        ]
    )
    right = "<br/>".join(
        [
            "<b>P(P38 PASS | P110 not structured)</b>",
            "= (19 + 1) / (49 + 2)",
            "= 20/51",
            f"= {_n(facts['p_other'], 4)}",
        ]
    )
    return [
        Paragraph("4. Naive Bayes &mdash; How P110 Becomes the Next Pattern", styles["Head"]),
        Paragraph("How strongly does P38 PASS support P110?", styles["Ask"]),
        _side_by_side(left, right, styles, width),
        Spacer(1, 1.5 * mm),
        Paragraph("PASS is more likely when P110 is structured.", styles["BodyTight"]),
        Paragraph(
            "Likelihood ratio &mdash; a number that tells us whether the new observation supports or weakens the candidate.",
            styles["BodyTight"],
        ),
        _callout(
            f"Evidence ratio = (5/6) / (20/51) = {_n(facts['ratio'], 3)}. Because the ratio is greater than 1, the observation pushes P110 upward.",
            styles,
            width,
        ),
        Spacer(1, 1.5 * mm),
        _table(
            [
                ["", "Score", "Rank"],
                ["P110 before P38", _n(facts["before"], 6), f"#{facts['rank_before']}"],
                ["P110 after P38 PASS", _n(facts["after"], 6), f"#{facts['rank_after']}"],
            ],
            [70 * mm, 46 * mm, 46 * mm],
        ),
        Spacer(1, 1.5 * mm),
        _callout(
            f"If we only removed P38 from the list, P110 would move from #{facts['rank_before']} to #{facts['rank_removed']}. The PASS observation itself moves P110 from #{facts['rank_removed']} to #{facts['rank_after']}.",
            styles,
            width,
        ),
        Spacer(1, 2 * mm),
        SummaryStack(),
        Spacer(1, 2 * mm),
        Paragraph(
            "For LOT_1 / DIE_04: Random Forest selects P38. P38 passes. Naive Bayes updates P110. P110 becomes #1. The next recommendation is P110.",
            styles["Final"],
        ),
    ]


def _document() -> BaseDocTemplate:
    doc = BaseDocTemplate(
        str(PDF_PATH),
        pagesize=A4,
        leftMargin=LEFT,
        rightMargin=RIGHT,
        topMargin=TOP,
        bottomMargin=BOTTOM,
        title="How Our Adaptive Scan Pattern Recommendation Works",
        author="Adaptive scan pattern recommendation project",
    )
    frame = Frame(LEFT, BOTTOM, PAGE_W - LEFT - RIGHT, PAGE_H - TOP - BOTTOM, id="body", showBoundary=0)
    doc.addPageTemplates([PageTemplate(id="body", frames=[frame], onPage=_decorate)])
    return doc


def _decorate(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFillColor(GOLD)
    canvas.rect(0, 0, PAGE_W, 2 * mm, fill=1, stroke=0)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(LEFT, 6 * mm, "LOT_1 / DIE_04")
    canvas.drawRightString(PAGE_W - RIGHT, 6 * mm, f"{canvas.getPageNumber()} of 6")
    canvas.restoreState()


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "Title": ParagraphStyle("Title", fontName="Helvetica-Bold", fontSize=16.5, leading=20, textColor=NAVY, alignment=TA_CENTER, spaceAfter=1.5 * mm),
        "Subtitle": ParagraphStyle("Subtitle", fontName="Helvetica", fontSize=10.5, leading=13, textColor=BLUE, alignment=TA_CENTER, spaceAfter=1 * mm),
        "Case": ParagraphStyle("Case", fontName="Helvetica-Bold", fontSize=11, leading=13, textColor=TEAL, alignment=TA_CENTER, spaceAfter=1 * mm),
        "Head": ParagraphStyle("Head", fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=NAVY, spaceAfter=2 * mm),
        "SubHead": ParagraphStyle("SubHead", fontName="Helvetica-Bold", fontSize=10, leading=12, textColor=BLUE, spaceBefore=2.2 * mm, spaceAfter=1 * mm),
        "Lead": ParagraphStyle("Lead", fontName="Helvetica", fontSize=11, leading=14, textColor=INK, alignment=TA_CENTER, spaceAfter=2 * mm),
        "Body": ParagraphStyle("Body", fontName="Helvetica", fontSize=10, leading=13, textColor=INK, spaceAfter=1.6 * mm),
        "BodyTight": ParagraphStyle("BodyTight", fontName="Helvetica", fontSize=9.5, leading=12, textColor=INK, spaceAfter=1.2 * mm),
        "One": ParagraphStyle("One", fontName="Helvetica", fontSize=9.5, leading=12, textColor=INK, spaceAfter=0.6 * mm),
        "Ask": ParagraphStyle("Ask", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=BLUE, spaceBefore=1 * mm, spaceAfter=1.4 * mm),
        "Final": ParagraphStyle("Final", fontName="Helvetica-Bold", fontSize=10, leading=13.5, textColor=NAVY, alignment=TA_CENTER),
        "BigNumber": ParagraphStyle("BigNumber", fontName="Helvetica-Bold", fontSize=18, leading=21, textColor=NAVY, alignment=TA_CENTER, spaceAfter=1 * mm),
        "Callout": ParagraphStyle("Callout", fontName="Helvetica", fontSize=9.5, leading=12.5, textColor=NAVY),
        "Calc": ParagraphStyle("Calc", fontName="Helvetica", fontSize=8.5, leading=11.5, textColor=INK),
        "Chip": ParagraphStyle("Chip", fontName="Helvetica", fontSize=8, leading=10, textColor=NAVY, alignment=TA_CENTER),
        "MetricLabel": ParagraphStyle("MetricLabel", fontName="Helvetica", fontSize=9, leading=11, textColor=MUTED),
        "MetricValue": ParagraphStyle("MetricValue", fontName="Helvetica-Bold", fontSize=11, leading=13, textColor=NAVY, alignment=TA_LEFT),
    }


def _callout(text: str, styles, width: float) -> Table:
    table = Table([[Paragraph(text, styles["Callout"])]], colWidths=[width])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), CALLOUT),
                ("BOX", (0, 0), (-1, -1), 1.25, TEAL),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return table


def _table(rows: list[list[str]], widths: list[float]) -> Table:
    wrapped = []
    head = ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=white, alignment=TA_CENTER)
    cell = ParagraphStyle("td", fontName="Helvetica", fontSize=9, leading=11, textColor=INK, alignment=TA_CENTER)
    first = ParagraphStyle("td0", fontName="Helvetica", fontSize=8.5, leading=11, textColor=INK, alignment=TA_LEFT)
    for r_index, row in enumerate(rows):
        wrapped.append(
            [
                Paragraph(value, head if r_index == 0 else (first if c_index == 0 else cell))
                for c_index, value in enumerate(row)
            ]
        )
    table = Table(wrapped, colWidths=widths)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("BACKGROUND", (0, 1), (-1, -1), white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, PALE]),
                ("GRID", (0, 0), (-1, -1), 0.3, LINE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def _metric_table(pairs: list[tuple[str, str]], width: float) -> Table:
    label = ParagraphStyle("ml", fontName="Helvetica", fontSize=9, leading=11, textColor=MUTED)
    value = ParagraphStyle("mv", fontName="Helvetica-Bold", fontSize=11, leading=13, textColor=NAVY)
    rows = [[Paragraph(name, label), Paragraph(number, value)] for name, number in pairs]
    table = Table(rows, colWidths=[width * 0.62, width * 0.38])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), PALE),
                ("BOX", (0, 0), (-1, -1), 1, BLUE),
                ("LINEBELOW", (0, 0), (-1, -2), 0.3, LINE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("BACKGROUND", (0, 2), (-1, 2), WARM),
            ]
        )
    )
    return table


def _side_by_side(left: str, right: str, styles, width: float) -> Table:
    gap = 4 * mm
    col = (width - gap) / 2
    table = Table(
        [[Paragraph(left, styles["Calc"]), "", Paragraph(right, styles["Calc"])]],
        colWidths=[col, gap, col],
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), PALE),
                ("BACKGROUND", (2, 0), (2, 0), WARM),
                ("BOX", (0, 0), (0, 0), 0.8, BLUE),
                ("BOX", (2, 0), (2, 0), 0.8, GOLD),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 6),
                ("RIGHTPADDING", (0, 0), (0, 0), 6),
                ("LEFTPADDING", (2, 0), (2, 0), 6),
                ("RIGHTPADDING", (2, 0), (2, 0), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _banner(text: str, fill: Color, ink: Color) -> "Banner":
    return Banner(text, fill, ink)


GREEN_PALE = Color(0.886, 0.949, 0.910)


class Banner(Flowable):
    def __init__(self, text: str, fill: Color, ink: Color) -> None:
        super().__init__()
        self.text = text
        self.fill = fill
        self.ink = ink

    def wrap(self, aw, ah):
        self.width = aw
        self.height = 7.2 * mm
        return aw, self.height

    def draw(self) -> None:
        self.canv.setFillColor(self.fill)
        self.canv.roundRect(0, 0, self.width, self.height, 3, fill=1, stroke=0)
        self.canv.setFillColor(self.ink)
        self.canv.setFont("Helvetica-Bold", 9)
        self.canv.drawCentredString(self.width / 2, 2.2 * mm, self.text)


class ArrowStack(Flowable):
    def __init__(self, steps: list[tuple[str, Color]], box_h: float = 7 * mm, gap: float = 2.4 * mm) -> None:
        super().__init__()
        self.steps = steps
        self.box_h = box_h
        self.gap = gap

    def wrap(self, aw, ah):
        self.width = aw
        count = len(self.steps)
        self.height = count * self.box_h + max(0, count - 1) * self.gap
        return aw, self.height

    def draw(self) -> None:
        y = self.height
        box_w = min(self.width * 0.78, 128 * mm)
        x = (self.width - box_w) / 2
        for index, (text, fill) in enumerate(self.steps):
            y -= self.box_h
            _round_box(self.canv, x, y, box_w, self.box_h, text, fill)
            if index < len(self.steps) - 1:
                _down_arrow(self.canv, self.width / 2, y, y - self.gap)


class P38ScoreFlow(Flowable):
    """P38 features go into 100 trees, and those probabilities are averaged."""

    def __init__(self, score: str) -> None:
        super().__init__()
        self.score = score

    def wrap(self, aw, ah):
        self.width = aw
        self.height = 92 * mm
        return aw, self.height

    def draw(self) -> None:
        c = self.canv
        w = self.width
        y = self.height

        def box(text: str, height: float, fill: Color, fraction: float, size: float = 8, bold: bool = False) -> float:
            nonlocal y
            y -= height
            box_w = w * fraction
            _round_box(c, (w - box_w) / 2, y, box_w, height, text, fill, size=size, bold=bold)
            return y

        def arrow(gap: float = 3.2 * mm) -> None:
            nonlocal y
            _down_arrow(c, w / 2, y, y - gap)
            y -= gap

        box("P38", 6.4 * mm, PALE, 0.26, size=10, bold=True)
        arrow()
        box("30 input features", 6.4 * mm, white, 0.46, size=8.5)
        arrow()
        box("Random Forest\n100 Trees", 10 * mm, PALE, 0.46, size=9, bold=True)
        branch_y = y - 3 * mm
        _down_arrow(c, w / 2, y, branch_y)
        c.setStrokeColor(TEAL)
        c.setFillColor(TEAL)
        c.setLineWidth(1)
        centers = (w * 0.18, w * 0.50, w * 0.82)
        c.line(centers[0], branch_y, centers[2], branch_y)
        tree_h = 6.6 * mm
        tree_y = branch_y - 2.6 * mm - tree_h
        for center, label in zip(centers, ("Tree 1", "Tree 2", "Tree 100"), strict=True):
            c.line(center, branch_y, center, tree_y + tree_h)
            _round_box(c, center - 15 * mm, tree_y, 30 * mm, tree_h, label, white, size=8)
        prob_h = 6.2 * mm
        prob_y = tree_y - 3 * mm - prob_h
        for center in centers:
            _down_arrow(c, center, tree_y, prob_y + prob_h)
            _round_box(c, center - 13 * mm, prob_y, 26 * mm, prob_h, "0.xxx", PALE, size=8)
        join_y = prob_y - 3 * mm
        for center in centers:
            c.setStrokeColor(TEAL)
            c.line(center, prob_y, center, join_y)
        c.line(centers[0], join_y, centers[2], join_y)
        y = join_y
        arrow(3.2 * mm)
        box("Average", 6.4 * mm, white, 0.34, size=8.5, bold=True)
        arrow()
        box(self.score, 7.2 * mm, WARM, 0.52, size=10, bold=True)
        arrow()
        box("Rank #1", 6.6 * mm, GREEN_PALE, 0.32, size=10, bold=True)


class EvidenceSplit(Flowable):
    def __init__(self, structured_dies: int, other_dies: int, structured_pass: int, other_pass: int, structured_pct: int, other_pct: int) -> None:
        super().__init__()
        self.structured_dies = structured_dies
        self.other_dies = other_dies
        self.structured_pass = structured_pass
        self.other_pass = other_pass
        self.structured_pct = structured_pct
        self.other_pct = other_pct

    def wrap(self, aw, ah):
        self.width = aw
        self.height = 46 * mm
        return aw, self.height

    def draw(self) -> None:
        c = self.canv
        w = self.width
        _round_box(c, w * 0.34, self.height - 8 * mm, w * 0.32, 7.5 * mm, "P38 PASS", WARM, size=8, bold=True)
        _down_arrow(c, w / 2, self.height - 8 * mm, self.height - 12 * mm)
        c.setStrokeColor(TEAL)
        c.setLineWidth(1)
        c.line(w * 0.25, self.height - 12 * mm, w * 0.75, self.height - 12 * mm)
        columns = [
            (0.08, PALE, "P110 structured", f"{self.structured_dies} dies", f"{self.structured_pass} PASS", f"{self.structured_pct}%"),
            (0.54, white, "P110 not structured", f"{self.other_dies} dies", f"{self.other_pass} PASS", f"{self.other_pct}%"),
        ]
        for x_frac, fill, title, dies, passed, pct in columns:
            x = w * x_frac
            cx = x + w * 0.19
            c.line(cx, self.height - 12 * mm, cx, 34 * mm)
            _round_box(c, x, 14 * mm, w * 0.38, 20 * mm, "", fill, size=8)
            c.setFillColor(NAVY)
            c.setFont("Helvetica-Bold", 8)
            c.drawCentredString(cx, 28.4 * mm, title)
            c.setFont("Helvetica", 8)
            c.setFillColor(INK)
            c.drawCentredString(cx, 24.2 * mm, dies)
            c.drawCentredString(cx, 20.2 * mm, passed)
            c.setFillColor(TEAL)
            c.setFont("Helvetica-Bold", 11)
            c.drawCentredString(cx, 15.6 * mm, pct)


class SummaryStack(Flowable):
    def wrap(self, aw, ah):
        self.width = aw
        self.height = 46 * mm
        return aw, self.height

    def draw(self) -> None:
        cards = [
            ("RANDOM FOREST", "Starting belief", PALE),
            ("NAIVE BAYES", "Evidence update", WARM),
            ("ADAPTIVE AGENT", "Next pattern", GREEN_PALE),
        ]
        box_h = 11 * mm
        gap = 4.2 * mm
        box_w = min(self.width * 0.62, 92 * mm)
        x = (self.width - box_w) / 2
        y = self.height
        for index, (title, role, fill) in enumerate(cards):
            y -= box_h
            _round_box(self.canv, x, y, box_w, box_h, f"{title}\n{role}", fill, size=8, bold=True)
            if index < len(cards) - 1:
                _down_arrow(self.canv, self.width / 2, y, y - gap)
                y -= gap


def _round_box(canvas, x, y, w, h, text: str, fill: Color, size: float = 7.5, bold: bool = False) -> None:
    canvas.setFillColor(fill)
    canvas.setStrokeColor(BLUE)
    canvas.setLineWidth(0.8)
    canvas.roundRect(x, y, w, h, 2.5, fill=1, stroke=1)
    if not text:
        return
    canvas.setFillColor(NAVY)
    canvas.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    lines = text.split("\n")
    line_h = size + 1.4
    text_top = y + (h + line_h * len(lines)) / 2 - size
    for line in lines:
        canvas.drawCentredString(x + w / 2, text_top, line)
        text_top -= line_h


def _down_arrow(canvas, x: float, y_top: float, y_bottom: float) -> None:
    if y_top <= y_bottom + 1.5 * mm:
        return
    canvas.setStrokeColor(TEAL)
    canvas.setFillColor(TEAL)
    canvas.setLineWidth(1.1)
    canvas.line(x, y_top, x, y_bottom + 1.7 * mm)
    path = canvas.beginPath()
    path.moveTo(x, y_bottom)
    path.lineTo(x - 1.35 * mm, y_bottom + 1.9 * mm)
    path.lineTo(x + 1.35 * mm, y_bottom + 1.9 * mm)
    path.close()
    canvas.drawPath(path, fill=1, stroke=0)


def _focus(trace: dict, pattern_id: int) -> dict:
    for row in trace["focus_features"]:
        if int(row["pattern_id"]) == pattern_id:
            return row
    raise KeyError(pattern_id)


def _nb_focus(trace: dict, pattern_id: int) -> dict:
    for row in trace["naive_bayes"]["observations"][0]["focus"]:
        if int(row["candidate_pattern"]) == pattern_id:
            return row
    raise KeyError(pattern_id)


def _n(value: float, digits: int) -> str:
    return f"{float(value):.{digits}f}"


def _pct(rate: float) -> str:
    return f"{float(rate) * 100:.2f}%"


def _page_count(path: Path) -> int:
    try:
        from pypdf import PdfReader
    except ImportError:
        data = path.read_bytes()
        return data.count(b"/Type /Page") - data.count(b"/Type /Pages")
    return len(PdfReader(str(path)).pages)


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
        "src/recommendation/recommender.py",
        "src/recommendation/adaptive_engine.py",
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
