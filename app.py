from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import duckdb

from src.ask_data import answer_question


ROOT = Path(__file__).resolve().parent
ORDERS = pd.read_csv(ROOT / "data" / "processed" / "orders_with_economics.csv",
                     parse_dates=["created_at", "order_date"])
ASSIGNMENTS = pd.read_csv(ROOT / "data" / "raw" / "experiment_assignment.csv")
AUDIT = pd.read_csv(ROOT / "data" / "audit" / "data_quality_audit.csv")
ANSWERS = pd.read_csv(ROOT / "outputs" / "answer_table.csv")
EXPERIMENT = pd.read_csv(ROOT / "outputs" / "experiment_results.csv")
WEEKLY = pd.read_csv(ROOT / "outputs" / "weekly_experiment_novelty.csv")
FORECAST = pd.read_csv(ROOT / "outputs" / "night_demand_forecast.csv", parse_dates=["date"])
CUSTOMER = pd.read_csv(ROOT / "outputs" / "customer_daytime_behavior.csv")


st.set_page_config(page_title="Zippto Night Owl", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown("""
<style>
.block-container {padding-top: 1.2rem; padding-bottom: 2rem;}
[data-testid="stMetricValue"] {font-size: 1.5rem;}
</style>
""", unsafe_allow_html=True)

st.title("Zippto Night Owl – Profitability & Growth Intelligence")

st.sidebar.header("Filters")
cities = st.sidebar.multiselect("City", sorted(ORDERS["city"].dropna().unique()),
                                default=sorted(ORDERS["city"].dropna().unique()))
hour_bands = st.sidebar.multiselect("Hour band", ["Night (00-04)", "Day (04-24)"],
                                    default=["Night (00-04)", "Day (04-24)"])
groups = st.sidebar.multiselect("Experiment group", ["free_delivery", "control"],
                                default=["free_delivery", "control"])
stores = st.sidebar.multiselect("Store", sorted(ORDERS["store_id"].dropna().unique()))
min_date = ORDERS["created_at"].min().date()
max_date = ORDERS["created_at"].max().date()
date_range = st.sidebar.date_input("Date range", (min_date, max_date),
                                   min_value=min_date, max_value=max_date)

week_options = sorted(ORDERS["week"].unique())
weeks = st.sidebar.multiselect("Week", week_options, default=week_options)

filtered = ORDERS.copy()
if cities:
    filtered = filtered[filtered["city"].isin(cities)]
if stores:
    filtered = filtered[filtered["store_id"].isin(stores)]
if weeks:
    filtered = filtered[filtered["week"].isin(weeks)]
if "Night (00-04)" not in hour_bands:
    filtered = filtered[~filtered["is_night"]]
if "Day (04-24)" not in hour_bands:
    filtered = filtered[filtered["is_night"]]
if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1]) + pd.Timedelta(days=1)
    filtered = filtered[(filtered["created_at"] >= start) & (filtered["created_at"] < end)]

assigned_ids = ASSIGNMENTS.loc[ASSIGNMENTS["experiment_group"].isin(groups), "customer_id"]
filtered = filtered[filtered["customer_id"].isin(assigned_ids)]

page = st.sidebar.radio("Page", [
    "Executive Overview", "Unit Economics", "Experiment Analysis",
    "Customer Behavior", "Data Quality", "Business Questions",
    "Demand Forecast", "Ask the Data",
])


def download(df, label):
    st.download_button(f"Download {label} CSV", df.to_csv(index=False).encode("utf-8"),
                       f"{label.lower().replace(' ', '_')}.csv", "text/csv")


if page == "Executive Overview":
    if filtered.empty:
        st.warning("No orders match the selected filters.")
    else:
        cards = st.columns(4)
        card_values = [
            ("Total delivered orders", f"{len(filtered):,.0f}"),
            ("GMV", f"INR {filtered['gmv'].sum():,.2f}"),
            ("Net GMV", f"INR {filtered['net_gmv'].sum():,.2f}"),
            ("Average order value", f"INR {filtered['gmv'].mean():,.2f}"),
            ("Contribution margin per order", f"INR {filtered['contribution_margin'].mean():,.2f}"),
            ("Repeat rate", f"{(filtered.groupby('customer_id').size().ge(2).mean()*100):.2f}%"),
            ("On-time delivery", f"{(filtered['delivered_minutes'].le(filtered['promised_minutes']).mean()*100):.2f}%"),
            ("Refund rate", f"{(filtered['refund_gmv'].sum()/filtered['gmv'].sum()*100):.2f}%"),
        ]
        for i, (label, value) in enumerate(card_values):
            cards[i % 4].metric(label, value)

        night_share = filtered["is_night"].mean() * 100
        st.metric("Night order share", f"{night_share:.2f}%")
        download(filtered, "Filtered orders")

elif page == "Unit Economics":
    city_cm = filtered.groupby("city", as_index=False)["contribution_margin"].mean()
    st.plotly_chart(px.bar(city_cm, x="city", y="contribution_margin",
                           title="City-wise contribution margin per order",
                           labels={"contribution_margin": "INR"}), use_container_width=True)
    hourly = filtered.groupby("hour", as_index=False)["contribution_margin"].mean()
    st.plotly_chart(px.line(hourly, x="hour", y="contribution_margin",
                            title="Hourly contribution margin",
                            markers=True), use_container_width=True)
    night_day = filtered.assign(band=filtered["is_night"].map({True: "Night", False: "Day"}))
    st.plotly_chart(px.box(night_day, x="band", y="contribution_margin",
                           title="Night versus day contribution margin"), use_container_width=True)
    weekly = filtered.groupby("week", as_index=False)["contribution_margin"].sum()
    st.plotly_chart(px.line(weekly, x="week", y="contribution_margin",
                            title="Weekly contribution margin", markers=True), use_container_width=True)
    store_cm = filtered.groupby(["store_id", "city"], as_index=False)["contribution_margin"].sum()
    st.plotly_chart(px.bar(store_cm.sort_values("contribution_margin"),
                           x="contribution_margin", y="store_id", orientation="h",
                           title="Store-level contribution margin"), use_container_width=True)

elif page == "Experiment Analysis":
    st.dataframe(EXPERIMENT, use_container_width=True)
    st.plotly_chart(px.bar(EXPERIMENT, x="metric", y=["free_delivery", "control"], barmode="group",
                           title="Free delivery versus control"), use_container_width=True)
    st.plotly_chart(px.line(WEEKLY, x="week", y="night_orders", color="experiment_group",
                            title="Weekly novelty effect", markers=True), use_container_width=True)
    download(EXPERIMENT, "Experiment results")

elif page == "Customer Behavior":
    st.plotly_chart(px.bar(CUSTOMER, x="night_user", y=["mean_pre_orders", "mean_post_orders"],
                           barmode="group",
                           title="Pre/post behavior: night users versus other users"), use_container_width=True)
    st.plotly_chart(px.bar(CUSTOMER, x="night_user", y="mean_post_day_orders",
                           title="Post-launch daytime orders by prior night-user status"), use_container_width=True)
    download(CUSTOMER, "Customer behavior")

elif page == "Data Quality":
    c1, c2, c3 = st.columns(3)
    c1.metric("Raw rows", "340,249")
    c2.metric("Cleaned delivered orders", f"{len(ORDERS):,.0f}")
    c3.metric("UTC timestamps", "102,224")
    st.dataframe(AUDIT, use_container_width=True)
    download(AUDIT, "Data quality audit")

elif page == "Business Questions":
    for _, row in ANSWERS.iterrows():
        with st.expander(f"{int(row['question_number'])}. {row['business_question']}"):
            st.markdown(f"**Answer:** {row['exact_calculated_answer']}")
            st.write(row["calculation_explanation"])
            st.write(row["business_interpretation"])
            st.code(row["executable_sql_query"], language="sql")
    download(ANSWERS, "Business answers")

elif page == "Demand Forecast":
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=FORECAST["date"], y=FORECAST["forecast_night_orders"],
                             mode="lines+markers", name="Forecast"))
    fig.add_trace(go.Scatter(x=FORECAST["date"].tolist() + FORECAST["date"].tolist()[::-1],
                             y=FORECAST["upper_95"].tolist() + FORECAST["lower_95"].tolist()[::-1],
                             fill="toself", fillcolor="rgba(50,100,200,0.2)",
                             line=dict(color="rgba(255,255,255,0)"),
                             name="95% uncertainty"))
    fig.update_layout(title="Next four weeks of night order demand", xaxis_title="Date",
                      yaxis_title="Night orders")
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(FORECAST, use_container_width=True)
    download(FORECAST, "Night demand forecast")

else:
    question = st.text_input("Ask a question",
                             placeholder="For example: What is the GMV? or What are experiment results?")
    if question:
        con = duckdb.connect()
        con.execute("CREATE TABLE orders AS SELECT * FROM read_csv_auto(?)",
                    [str(ROOT / "data" / "processed" / "orders_with_economics.csv")])
        con.execute("CREATE TABLE assignments AS SELECT * FROM read_csv_auto(?)",
                    [str(ROOT / "data" / "raw" / "experiment_assignment.csv")])
        label, sql, result = answer_question(question, con)
        con.close()
        st.subheader(label)
        st.write(result)
        st.code(sql, language="sql")
