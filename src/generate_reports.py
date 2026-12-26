from pathlib import Path
import pandas as pd
import plotly.express as px
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
    Image, KeepTogether,
)


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
CHARTS = ROOT / "outputs" / "charts"
REPORTS.mkdir(parents=True, exist_ok=True)
CHARTS.mkdir(parents=True, exist_ok=True)


def page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(A4[0] - 0.6 * inch, 0.35 * inch,
                           f"Page {doc.page}")
    canvas.restoreState()


def make_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Cover", parent=styles["Title"],
                              fontSize=24, alignment=TA_CENTER, leading=30,
                              textColor=colors.HexColor("#1F4E78")))
    styles.add(ParagraphStyle(name="Section", parent=styles["Heading1"],
                              textColor=colors.HexColor("#1F4E78"),
                              spaceBefore=10, spaceAfter=6))
    return styles


def make_charts():
    orders = pd.read_csv(ROOT / "data" / "processed" / "orders_with_economics.csv",
                         parse_dates=["created_at"])
    launch = pd.Timestamp("2026-09-28")
    since = orders[orders["created_at"] >= launch]

    city = since.groupby("city")["net_gmv"].sum().sort_values(ascending=False).reset_index()
    fig = px.bar(city, x="city", y="net_gmv", title="Net GMV by City Since Launch")
    fig.write_image(CHARTS / "city_net_gmv.png", width=900, height=500)

    cm = since.groupby("is_night")["contribution_margin"].mean().reset_index()
    cm["band"] = cm["is_night"].map({True: "Night", False: "Day"})
    fig = px.bar(cm, x="band", y="contribution_margin",
                 title="Contribution Margin per Delivered Order")
    fig.write_image(CHARTS / "night_day_cm.png", width=900, height=500)

    exp = pd.read_csv(ROOT / "outputs" / "experiment_results.csv")
    fig = px.bar(exp, x="metric", y=["free_delivery", "control"], barmode="group",
                 title="Experiment Results")
    fig.write_image(CHARTS / "experiment.png", width=1000, height=550)

    forecast = pd.read_csv(ROOT / "outputs" / "night_demand_forecast.csv")
    fig = px.line(forecast, x="date", y="forecast_night_orders",
                  title="Four-Week Night Demand Forecast",
                  labels={"forecast_night_orders": "Night orders"})
    fig.write_image(CHARTS / "forecast.png", width=900, height=500)


def table_for_dataframe(df, widths=None, font_size=7):
    data = [[str(c) for c in df.columns]]
    for row in df.itertuples(index=False, name=None):
        data.append([str(v)[:80] for v in row])
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#F3F6F8")]),
    ]))
    return table


def cfo_memo():
    answers = pd.read_csv(ROOT / "outputs" / "answer_table.csv")
    exp = pd.read_csv(ROOT / "outputs" / "experiment_results.csv")
    night_cm = answers.loc[answers.question_number == 6, "exact_calculated_answer"].iloc[0]
    lift_row = exp.loc[exp.metric == "Night orders per assigned user"].iloc[0]
    repeat = answers.loc[answers.question_number == 8, "exact_calculated_answer"].iloc[0]

    doc = SimpleDocTemplate(str(REPORTS / "CFO_memo.pdf"), pagesize=A4,
                            rightMargin=0.7*inch, leftMargin=0.7*inch,
                            topMargin=0.7*inch, bottomMargin=0.7*inch)
    styles = make_styles()
    story = [
        Paragraph("CFO Decision Memo", styles["Cover"]),
        Spacer(1, 10),
        Paragraph("<b>Executive decision: OPTIMIZE, DO NOT EXPAND YET</b>", styles["Heading2"]),
        Paragraph(
            "Verified evidence shows night delivery is not economically sustainable at current scale. "
            "Continue only as a targeted, city/store-level growth investment with explicit stop-loss thresholds.",
            styles["BodyText"]),
        Spacer(1, 8),
        Paragraph("<b>Three verified evidence points</b>", styles["Heading2"]),
        Paragraph(
            f"1. Night contribution margin is <b>{night_cm.split(';')[0].replace('Night: ', '')}</b>, "
            "compared with positive daytime margin.",
            styles["BodyText"]),
        Paragraph(
            f"2. Night orders per assigned user were "
            f"<b>{lift_row['free_delivery']:.3f}</b> in free-delivery versus "
            f"<b>{lift_row['control']:.3f}</b> in control, with {lift_row['relative_lift_pct']:.2f}% relative lift.",
            styles["BodyText"]),
        Paragraph(f"3. Night repeat rate was <b>{repeat}</b>, indicating persistent habit formation.",
                  styles["BodyText"]),
        Spacer(1, 8),
        Paragraph("<b>Financial and growth impact</b>", styles["Heading2"]),
        Paragraph(
            "The loss is driven primarily by lower night basket value, the rider premium and allocated "
            "night-store operating costs. Growth results are statistically meaningful for night order frequency "
            "and repeat behavior, but conversion is not significant.",
            styles["BodyText"]),
        Paragraph("<b>Key risks</b>", styles["Heading2"]),
        Paragraph(
            "Eight post-launch weeks limit seasonality evidence; novelty effects may fade; experiment "
            "balancing and spillover require review; city/store cost allocation uses analytical estimates.",
            styles["BodyText"]),
        Paragraph("<b>Recommended next steps</b>", styles["Heading2"]),
        Paragraph(
            "Pause expansion, retain profitable store-night windows, renegotiate rider/store rates, "
            "test shorter hours or later launch windows, and require each city/store to meet a positive "
            "contribution-margin threshold before scale.",
            styles["BodyText"]),
        Paragraph("<b>Reconsider conditions</b>", styles["Heading2"]),
        Paragraph(
            "Reconsider expansion when night contribution margin turns positive for at least four consecutive "
            "weeks, night order frequency remains significant, and store-night utilization covers operating cost.",
            styles["BodyText"]),
    ]
    doc.build(story, onFirstPage=page_number, onLaterPages=page_number)


def final_report():
    answers = pd.read_csv(ROOT / "outputs" / "answer_table.csv")
    audit = pd.read_csv(ROOT / "data" / "audit" / "data_quality_audit.csv")
    experiment = pd.read_csv(ROOT / "outputs" / "experiment_results.csv")
    forecast_validation = pd.read_csv(ROOT / "outputs" / "forecast_validation.csv")

    doc = SimpleDocTemplate(str(REPORTS / "Zippto_Night_Owl_Report.pdf"), pagesize=A4,
                            rightMargin=0.55*inch, leftMargin=0.55*inch,
                            topMargin=0.55*inch, bottomMargin=0.55*inch)
    styles = make_styles()
    story = [
        Paragraph("Zippto Night Owl", styles["Cover"]),
        Paragraph("Midnight Delivery Profitability & Growth Analysis",
                  styles["Cover"]),
        Spacer(1, 20),
        Paragraph("Prepared from the supplied v1.1 dataset", styles["Heading2"]),
        PageBreak(),
        Paragraph("1. Executive Summary", styles["Section"]),
        Paragraph(
            "Night delivery is margin-negative at the evaluated scale, while the experiment indicates "
            "growth in night order frequency and repeat behavior. The appropriate decision is optimization "
            "rather than immediate expansion.",
            styles["BodyText"]),
        Paragraph("2. Business Problem", styles["Section"]),
        Paragraph(
            "Zippto launched midnight-to-4 AM delivery in four cities and tested waived delivery fees "
            "in a randomized half of assigned users.", styles["BodyText"]),
        Paragraph("3. Dataset Description", styles["Section"]),
        Paragraph(
            "The supplied dataset contains 340,249 raw order rows, 42,000 customers, 28 stores, "
            "240 riders and 42,000 experiment assignments.", styles["BodyText"]),
        Paragraph("4. Data Cleaning Methodology", styles["Section"]),
        Paragraph(
            "Cleaning canonicalized cities, converted legacy_pos UTC timestamps to IST, reconciled "
            "refund suffix rows to original IDs, removed test and invalid records, and resolved duplicate IDs.",
            styles["BodyText"]),
        table_for_dataframe(audit, widths=[1.25*inch, 0.65*inch, 2.6*inch, 0.55*inch],
                            font_size=6),
        PageBreak(),
        Paragraph("5. Unit Economics", styles["Section"]),
        Paragraph(
            "Net revenue uses 22% of net GMV after discounts plus delivery fee. Rider cost comes from "
            "the supplied hourly sheet, packaging is INR 7 per order, and night-store cost is INR 2,300 "
            "per eligible store-night. All 896 store-night costs reconcile exactly.",
            styles["BodyText"]),
        Image(str(CHARTS / "night_day_cm.png"), width=6.7*inch, height=3.7*inch),
        Image(str(CHARTS / "city_net_gmv.png"), width=6.7*inch, height=3.7*inch),
        PageBreak(),
        Paragraph("6. Twelve Business Questions", styles["Section"]),
        table_for_dataframe(answers[["question_number", "business_question",
                                     "exact_calculated_answer"]],
                            widths=[0.45*inch, 4.1*inch, 1.7*inch], font_size=7),
        Paragraph("All 12 executable SQL queries are available in sql/business_questions.sql.",
                  styles["BodyText"]),
        PageBreak(),
        Paragraph("7. Experiment Methodology and Results", styles["Section"]),
        Paragraph(
            "The experiment uses intention-to-treat analysis over all 42,000 assigned users. "
            "User-level bootstrap confidence intervals and Welch tests account for repeated orders.",
            styles["BodyText"]),
        table_for_dataframe(experiment, widths=[1.7*inch, 0.85*inch, 0.85*inch,
                                                0.8*inch, 0.65*inch, 0.65*inch,
                                                0.65*inch], font_size=6),
        Image(str(CHARTS / "experiment.png"), width=6.7*inch, height=3.7*inch),
        PageBreak(),
        Paragraph("8. Customer Behavior", styles["Section"]),
        Paragraph(
            "Night repeat rate is high, supporting habit formation. Observed daytime behavior "
            "requires pre-existing difference controls and cannot establish causality.",
            styles["BodyText"]),
        Paragraph("9. Demand Forecast", styles["Section"]),
        table_for_dataframe(forecast_validation, widths=[2*inch]*5, font_size=8),
        Image(str(CHARTS / "forecast.png"), width=6.7*inch, height=3.7*inch),
        Paragraph("The seasonal-naive model is a conservative baseline, with only 56 post-launch "
                  "days available for validation.", styles["BodyText"]),
        PageBreak(),
        Paragraph("10. CFO Decision Memo", styles["Section"]),
        Paragraph(
            "Decision: optimize and selectively continue night delivery. Do not expand until "
            "store/city contribution margins remain positive and growth persistence is confirmed.",
            styles["BodyText"]),
        Paragraph("11. AI Judgment", styles["Section"]),
        Paragraph(
            "AI generated analysis code and report scaffolding. SQL and Python outputs were reconciled "
            "through independent queries and automated tests. A genuine development mistake was duplicate "
            "refund handling initially; the correction aggregated refund rows by original order ID before "
            "joining them to delivered orders.",
            styles["BodyText"]),
        PageBreak(),
        Paragraph("13. Dashboard Screenshot", styles["Section"]),
        Image(str(CHARTS / "dashboard_overview.png"), width=6.7*inch, height=8.2*inch),
        Paragraph("12. Limitations and Conclusion", styles["Section"]),
        Paragraph(
            "Results are limited by eight post-launch weeks, fixed cost allocation, and the inability "
            "to infer individual-level causality from all observed daytime behavior. Final investment "
            "decisions require CFO and operating review.",
            styles["BodyText"]),
    ]
    doc.build(story, onFirstPage=page_number, onLaterPages=page_number)


def main():
    make_charts()
    cfo_memo()
    final_report()
    print("Generated reports/CFO_memo.pdf")
    print("Generated reports/Zippto_Night_Owl_Report.pdf")


if __name__ == "__main__":
    main()
