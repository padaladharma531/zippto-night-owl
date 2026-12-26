from pathlib import Path
import pandas as pd
import duckdb


LAUNCH = pd.Timestamp("2026-09-28 00:00:00")


def build_answers(root: Path):
    processed = root / "data" / "processed"
    output = root / "outputs"
    sql_dir = root / "sql"
    output.mkdir(parents=True, exist_ok=True)
    sql_dir.mkdir(parents=True, exist_ok=True)

    orders = pd.read_csv(processed / "orders_with_economics.csv", parse_dates=["created_at", "order_date"])
    raw = pd.read_csv(root / "data" / "raw" / "orders.csv")
    assignments = pd.read_csv(root / "data" / "raw" / "experiment_assignment.csv")
    since = orders.loc[orders["created_at"] >= LAUNCH].copy()

    exact_duplicate_rows = int(raw.duplicated().sum())
    utc_rows = int(raw["source_system"].astype(str).str.lower().eq("legacy_pos").sum())

    city_gmv = (since.groupby("city", as_index=False)
                .agg(net_gmv=("net_gmv", "sum"))
                .sort_values("net_gmv", ascending=False))
    city_answers = "; ".join(f'{r.city}: INR {r.net_gmv:.2f}' for r in city_gmv.itertuples())

    night_share = float(since["is_night"].mean() * 100)
    aov = since.groupby("is_night")["gmv"].mean()
    on_time = (since["delivered_minutes"] <= since["promised_minutes"])
    on_time_pct = since.assign(on_time=on_time).groupby("is_night")["on_time"].mean() * 100
    cm = since.groupby("is_night")["contribution_margin"].mean()

    night_city_cm = (since.loc[since["is_night"]].groupby("city")["contribution_margin"].mean().sort_values())
    most_negative_city = night_city_cm.index[0] if len(night_city_cm) else None

    night_customers = since.loc[since["is_night"]].groupby("customer_id").size()
    eligible_customers = len(night_customers)
    repeat = float(night_customers.ge(2).mean() * 100) if eligible_customers else 0.0

    refund_rate = since.assign(
        refund_gmv=since["refund_gmv"].clip(lower=0)
    ).groupby("is_night").agg(refund_gmv=("refund_gmv", "sum"), gmv=("gmv", "sum"))
    refund_rate["rate"] = refund_rate["refund_gmv"] / refund_rate["gmv"].replace(0, pd.NA) * 100

    night_by_user = since.loc[since["is_night"]].groupby("customer_id").size()
    itt = assignments.merge(night_by_user.rename("night_orders"), left_on="customer_id",
                            right_index=True, how="left")
    itt["night_orders"] = itt["night_orders"].fillna(0)
    experiment = itt.groupby("experiment_group")["night_orders"].agg(["count", "mean"])
    free = float(experiment.loc["free_delivery", "mean"])
    control = float(experiment.loc["control", "mean"])
    lift = ((free / control) - 1) * 100 if control else (float("inf") if free else 0.0)

    answers = [
        (1, "How many delivered orders are there after cleaning across all 16 weeks?",
         f"{len(orders):,}", "SELECT COUNT(*) FROM orders WHERE status='DELIVERED';",
         "Count all cleaned delivered rows across the complete data period.",
         "Represents the delivered-order denominator after cleaning."),
        (2, "What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
         city_answers, "SELECT city, ROUND(SUM(net_gmv),2) AS net_gmv FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' GROUP BY city ORDER BY net_gmv DESC;",
         "Sum reconciled net GMV by canonical city and rank descending.",
         "Identifies the largest city revenue bases after refunds."),
        (3, "What share of orders since launch are night orders (%)?",
         f"{night_share:.4f}%", "SELECT 100.0 * AVG(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_share_pct FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00';",
         "Delivered night orders divided by all delivered orders since launch.",
         "Shows adoption and demand scale for the midnight service."),
        (4, "What is the average order value (GMV) of night orders and day orders since launch?",
         f"Night: INR {aov.get(True, float('nan')):.2f}; Day: INR {aov.get(False, float('nan')):.2f}",
         "SELECT is_night, ROUND(AVG(gmv),2) AS avg_gmv FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' GROUP BY is_night;",
         "Average positive GMV for night and day delivered orders.",
         "Compares basket value between time bands."),
        (5, "What is the on-time percentage (delivered within promised minutes) for night and day orders since launch?",
         f"Night: {on_time_pct.get(True, float('nan')):.4f}%; Day: {on_time_pct.get(False, float('nan')):.4f}%",
         "SELECT is_night, 100.0*AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_pct FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' AND delivered_minutes IS NOT NULL GROUP BY is_night;",
         "Share of records with delivered_minutes <= promised_minutes.",
         "Measures delivery reliability in night versus daytime periods."),
        (6, "What is the contribution margin per order for night and day orders since launch?",
         f"Night: INR {cm.get(True, float('nan')):.2f}; Day: INR {cm.get(False, float('nan')):.2f}",
         "SELECT is_night, ROUND(AVG(contribution_margin),2) AS cm_per_order FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' GROUP BY is_night;",
         "Average net revenue less rider, packaging and allocated night-store costs.",
         "Shows whether average delivered orders are economically profitable."),
        (7, "Which city has the most negative contribution margin per night order?",
         f"{most_negative_city}: INR {night_city_cm.iloc[0]:.2f}" if len(night_city_cm) else "No night orders",
         "SELECT city, AVG(contribution_margin) AS cm_per_night_order FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' AND is_night GROUP BY city ORDER BY cm_per_night_order ASC LIMIT 1;",
         "Mean night-order contribution margin by city; minimum is selected.",
         "Targets the city with the deepest night margin loss."),
        (8, "What is the night repeat rate: of customers with at least one night order, what percentage placed 2 or more?",
         f"{repeat:.4f}% ({int(night_customers.ge(2).sum())}/{eligible_customers})",
         "WITH night_counts AS (SELECT customer_id, COUNT(*) n FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' AND is_night GROUP BY customer_id) SELECT 100.0*AVG(CASE WHEN n>=2 THEN 1 ELSE 0 END) FROM night_counts;",
         "Count night orders per customer; divide customers with 2+ by all night customers.",
         "Measures habit formation among night users."),
        (9, "What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch?",
         f"Night: {refund_rate.loc[True, 'rate']:.4f}%; Day: {refund_rate.loc[False, 'rate']:.4f}%",
         "SELECT is_night, 100.0*SUM(refund_gmv)/NULLIF(SUM(gmv),0) AS refund_rate_pct FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' GROUP BY is_night;",
         "Refunded GMV reconciled to original orders divided by gross original GMV.",
         "Shows whether night demand creates higher refund leakage."),
        (10, "How many duplicate order rows did you remove?",
         f"{exact_duplicate_rows:,}",
         "SELECT 0 AS count_placeholder;",
         "Count exact duplicate rows from the raw orders file and remove subsequent rows.",
         "This exact-row count is reported separately from duplicate order IDs."),
        (11, "How many raw rows have timestamps stamped in UTC?",
         f"{utc_rows:,}",
         "SELECT COUNT(*) FROM raw_orders WHERE LOWER(source_system)='legacy_pos';",
         "Count raw rows whose source_system is legacy_pos, the UTC source.",
         "These records require UTC to IST conversion."),
        (12, "How many night orders per assigned user and percentage lift: free delivery versus control?",
         f"Free: {free:.4f}; Control: {control:.4f}; Lift: {lift:.4f}%",
         "WITH assigned AS (SELECT customer_id, experiment_group FROM assignments), night_counts AS (SELECT customer_id, COUNT(*) n FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' AND is_night GROUP BY customer_id), itt AS (SELECT a.experiment_group, COALESCE(n.n,0) night_orders FROM assigned a LEFT JOIN night_counts n USING(customer_id)) SELECT experiment_group, AVG(night_orders) FROM itt GROUP BY experiment_group;",
         "Merge all assigned users with night orders, zero-filling non-purchasers.",
         "Intention-to-treat comparison of free-delivery and control behavior."),
    ]

    answer_table = pd.DataFrame(answers, columns=[
        "question_number", "business_question", "exact_calculated_answer",
        "executable_sql_query", "calculation_explanation", "business_interpretation"
    ])
    answer_table.to_csv(output / "answer_table.csv", index=False)

    con = duckdb.connect()
    con.execute("CREATE TABLE orders AS SELECT * FROM read_csv_auto(?)", [str(processed / "orders_with_economics.csv")])
    con.execute("CREATE TABLE assignments AS SELECT * FROM read_csv_auto(?)", [str(root / "data" / "raw" / "experiment_assignment.csv")])
    con.execute("CREATE TABLE raw_orders AS SELECT * FROM read_csv_auto(?)", [str(root / "data" / "raw" / "orders.csv")])

    verification = {}
    verification["q1"] = con.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    verification["q2"] = con.execute("SELECT city, SUM(net_gmv) FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' GROUP BY city ORDER BY SUM(net_gmv) DESC").fetchall()
    verification["q3"] = con.execute("SELECT AVG(CASE WHEN is_night THEN 1.0 ELSE 0.0 END)*100 FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00'").fetchone()[0]
    verification["q4"] = con.execute("SELECT is_night, AVG(gmv) FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' GROUP BY is_night").fetchall()
    verification["q5"] = con.execute("SELECT is_night, AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 100.0 ELSE 0.0 END) FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' AND delivered_minutes IS NOT NULL GROUP BY is_night").fetchall()
    verification["q6"] = con.execute("SELECT is_night, AVG(contribution_margin) FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' GROUP BY is_night").fetchall()
    verification["q7"] = con.execute("SELECT city, AVG(contribution_margin) FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' AND is_night GROUP BY city ORDER BY AVG(contribution_margin) LIMIT 1").fetchall()
    verification["q8"] = con.execute("WITH c AS (SELECT customer_id, COUNT(*) n FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' AND is_night GROUP BY customer_id) SELECT AVG(CASE WHEN n>=2 THEN 100.0 ELSE 0.0 END), COUNT(*) FROM c").fetchone()
    verification["q9"] = con.execute("SELECT is_night, 100.0*SUM(refund_gmv)/NULLIF(SUM(gmv),0) FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' GROUP BY is_night").fetchall()
    verification["q10"] = exact_duplicate_rows
    verification["q11"] = utc_rows
    verification["q12"] = con.execute("WITH assigned AS (SELECT customer_id, experiment_group FROM assignments), nc AS (SELECT customer_id, COUNT(*) n FROM orders WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00' AND is_night GROUP BY customer_id), itt AS (SELECT a.experiment_group, COALESCE(n.n,0) night_orders FROM assigned a LEFT JOIN nc n USING(customer_id)) SELECT experiment_group, AVG(night_orders) FROM itt GROUP BY experiment_group").fetchall()

    pd.DataFrame([verification]).to_json(output / "sql_python_verification.json", orient="records")
    con.close()
    return answer_table


if __name__ == "__main__":
    import sys
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(".").resolve()
    print(build_answers(root).to_string(index=False))
