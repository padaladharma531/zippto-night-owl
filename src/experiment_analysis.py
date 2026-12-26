from pathlib import Path
import pandas as pd
import numpy as np
from scipy import stats


LAUNCH = pd.Timestamp("2026-09-28 00:00:00")


def bootstrap_diff(a, b, metric, n_boot=1000, seed=42):
    rng = np.random.default_rng(seed)
    out = np.empty(n_boot)
    for i in range(n_boot):
        sa = rng.choice(a, size=len(a), replace=True)
        sb = rng.choice(b, size=len(b), replace=True)
        if metric == "mean":
            out[i] = sa.mean() - sb.mean()
        elif metric == "binary":
            out[i] = sa.mean() - sb.mean()
    return np.quantile(out, [0.025, 0.975])


def welch_p(a, b):
    return float(stats.ttest_ind(a, b, equal_var=False, nan_policy="omit").pvalue)


def build_experiment(root: Path):
    processed = root / "data" / "processed"
    output = root / "outputs"
    output.mkdir(parents=True, exist_ok=True)
    orders = pd.read_csv(processed / "orders_with_economics.csv", parse_dates=["created_at", "order_date"])
    customers = pd.read_csv(root / "data" / "raw" / "customers.csv")
    assignments = pd.read_csv(root / "data" / "raw" / "experiment_assignment.csv")

    expected = len(assignments) / 2
    counts = assignments["experiment_group"].value_counts()
    mismatch = stats.chisquare(counts.reindex(["free_delivery", "control"], fill_value=0).values,
                               f_exp=[expected, expected])
    # Pre-launch behavior from all cleaned delivered orders.
    pre = orders.loc[(orders["created_at"] < LAUNCH)].merge(
        assignments, on="customer_id", how="inner"
    )
    pre_user = pre.groupby(["experiment_group", "customer_id"]).agg(
        pre_orders=("order_id", "count"),
        pre_gmv=("gmv", "mean"),
    ).reset_index()
    pre_pivot = pre_user.groupby("experiment_group").agg(
        mean_pre_orders=("pre_orders", "mean"),
        mean_pre_gmv=("pre_gmv", "mean"),
    )

    since = orders.loc[orders["created_at"] >= LAUNCH].copy()
    night = since.loc[since["is_night"]]

    assigned_night = night.groupby("customer_id").agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
    )
    post = assignments.merge(assigned_night, left_on="customer_id", right_index=True, how="left")
    post["night_orders"] = post["night_orders"].fillna(0)
    post["night_gmv"] = post["night_gmv"].fillna(0)

    all_post = since.groupby("customer_id").agg(
        all_orders=("order_id", "count"),
        all_gmv=("gmv", "sum"),
        all_refund_gmv=("refund_gmv", "sum"),
        all_cm=("contribution_margin", "sum"),
    )
    user = post.merge(all_post, left_on="customer_id", right_index=True, how="left")
    user[["all_orders", "all_gmv", "all_refund_gmv", "all_cm"]] = user[
        ["all_orders", "all_gmv", "all_refund_gmv", "all_cm"]
    ].fillna(0)
    user["night_conversion"] = user["night_orders"].gt(0).astype(int)
    user["all_refund_rate"] = np.where(user["all_gmv"] > 0,
                                       user["all_refund_gmv"] / user["all_gmv"], 0)

    purchasers = since.groupby("customer_id").agg(
        aov=("gmv", "mean")
    ).reset_index()
    user = user.merge(purchasers, on="customer_id", how="left")

    night_repeat = night.groupby("customer_id").agg(night_repeat_orders=("order_id", "count"))
    night_repeat["night_repeat"] = night_repeat["night_repeat_orders"].ge(2).astype(int)
    user = user.merge(night_repeat[["night_repeat"]], left_on="customer_id", right_index=True, how="left")
    user["night_repeat"] = user["night_repeat"].fillna(0)

    rows = []
    for metric, col, kind in [
        ("Night conversion rate", "night_conversion", "binary"),
        ("Night orders per assigned user", "night_orders", "mean"),
        ("Order frequency (all orders)", "all_orders", "mean"),
        ("Average order value", "aov", "mean"),
        ("Refund rate", "all_refund_rate", "binary"),
        ("Night repeat rate", "night_repeat", "binary"),
        ("Contribution margin per assigned user", "all_cm", "mean"),
    ]:
        vals = {}
        for group in ["free_delivery", "control"]:
            s = user.loc[user["experiment_group"].eq(group), col].dropna()
            vals[group] = s
        a, b = vals["free_delivery"], vals["control"]
        absolute = float(a.mean() - b.mean())
        relative = float(absolute / b.mean() * 100) if b.mean() != 0 else np.nan
        ci = bootstrap_diff(a.to_numpy(), b.to_numpy(), kind)
        p = welch_p(a.to_numpy(), b.to_numpy())
        pooled_sd = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
        effect = absolute / pooled_sd if pooled_sd else 0.0
        rows.append({
            "metric": metric,
            "free_delivery": float(a.mean()),
            "control": float(b.mean()),
            "absolute_lift": absolute,
            "relative_lift_pct": relative,
            "ci_low": float(ci[0]),
            "ci_high": float(ci[1]),
            "p_value": p,
            "effect_size_cohens_d": float(effect),
        })

    experiment = pd.DataFrame(rows)
    experiment.to_csv(output / "experiment_results.csv", index=False)

    weekly = (night.groupby([night["created_at"].dt.to_period("W-SUN"), "customer_id"])
              .size().reset_index(name="night_orders"))
    weekly["week"] = weekly["created_at"].astype(str)
    weekly = weekly.merge(assignments, on="customer_id", how="left")
    weekly_summary = weekly.groupby(["week", "experiment_group"])["night_orders"].mean().reset_index()
    weekly_summary.to_csv(output / "weekly_experiment_novelty.csv", index=False)

    summary = {
        "assignment_free_delivery": int(counts.get("free_delivery", 0)),
        "assignment_control": int(counts.get("control", 0)),
        "sample_ratio_mismatch_chi2": float(mismatch.statistic),
        "sample_ratio_mismatch_p": float(mismatch.pvalue),
        "prelaunch_free_mean_orders": float(pre_pivot.loc["free_delivery", "mean_pre_orders"]) if "free_delivery" in pre_pivot.index else None,
        "prelaunch_control_mean_orders": float(pre_pivot.loc["control", "mean_pre_orders"]) if "control" in pre_pivot.index else None,
    }
    pd.DataFrame([summary]).to_csv(output / "experiment_summary.csv", index=False)
    return experiment, summary


if __name__ == "__main__":
    import sys
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(".").resolve()
    e, s = build_experiment(root)
    print(e.to_string(index=False))
