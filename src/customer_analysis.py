from pathlib import Path
import pandas as pd


LAUNCH = pd.Timestamp("2026-09-28 00:00:00")


def build_customer_analysis(root: Path):
    processed = root / "data" / "processed"
    output = root / "outputs"
    output.mkdir(parents=True, exist_ok=True)
    orders = pd.read_csv(processed / "orders_with_economics.csv", parse_dates=["created_at"])
    pre = orders.loc[orders["created_at"] < LAUNCH].copy()
    post = orders.loc[orders["created_at"] >= LAUNCH].copy()

    night_users = set(post.loc[post["is_night"], "customer_id"])
    pre_user = pre.groupby("customer_id").agg(pre_orders=("order_id", "count"), pre_gmv=("gmv", "sum")).reset_index()
    pre_user["night_user"] = pre_user["customer_id"].isin(night_users)
    post_user = post.groupby("customer_id").agg(post_orders=("order_id", "count"), post_gmv=("gmv", "sum"), post_day_orders=("is_night", lambda s: (~s.astype(bool)).sum())).reset_index()
    post_user["night_user"] = post_user["customer_id"].isin(night_users)
    compared = pre_user.merge(post_user, on=["customer_id", "night_user"], how="outer").fillna(0)

    summary = compared.groupby("night_user").agg(
        customers=("customer_id", "count"),
        mean_pre_orders=("pre_orders", "mean"),
        mean_post_orders=("post_orders", "mean"),
        mean_post_day_orders=("post_day_orders", "mean"),
    ).reset_index()
    summary.to_csv(output / "customer_daytime_behavior.csv", index=False)

    cohorts = post.groupby([post["created_at"].dt.to_period("W-SUN").astype(str), "customer_id"]).size().reset_index(name="orders")
    cohorts.to_csv(output / "customer_cohort_activity.csv", index=False)
    return summary


if __name__ == "__main__":
    import sys
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(".").resolve()
    print(build_customer_analysis(root).to_string(index=False))
