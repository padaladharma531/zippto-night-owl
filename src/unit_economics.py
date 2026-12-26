from pathlib import Path
import json
import pandas as pd
import numpy as np


LAUNCH = pd.Timestamp("2026-09-28 00:00:00")


def build_unit_economics(root: Path):
    processed = root / "data" / "processed"
    output_dir = root / "outputs"
    audit_dir = root / "data" / "audit"
    output_dir.mkdir(parents=True, exist_ok=True)
    audit_dir.mkdir(parents=True, exist_ok=True)

    orders = pd.read_csv(processed / "orders_cleaned.csv", parse_dates=["created_at", "order_date"])
    stores = pd.read_csv(root / "data" / "raw" / "stores.csv")
    rider_cost = pd.read_csv(root / "data" / "raw" / "cost_rider_by_hour.csv")
    with open(root / "data" / "raw" / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    margin_rate = float(cost_sheet["gross_margin_on_goods"])
    packaging = float(cost_sheet["packaging_cost_per_order"])
    night_store_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    rider_lookup = rider_cost.set_index("hour")["rider_cost_per_order"]
    orders["rider_cost"] = orders["hour"].map(rider_lookup).fillna(0)
    orders["packaging_cost"] = packaging
    orders["platform_revenue"] = margin_rate * (orders["net_gmv"] - orders["discount"]).clip(lower=0)
    orders["net_revenue"] = (orders["platform_revenue"] + orders["delivery_fee"]).clip(lower=0)

    since_launch = orders["created_at"] >= LAUNCH
    night_since_launch = since_launch & orders["is_night"]

    end_date = orders["created_at"].max().normalize()
    night_enabled = stores.loc[stores["night_enabled"].astype(bool)].copy()
    dates = pd.date_range(LAUNCH.normalize(), end_date, freq="D")
    calendar = (night_enabled.assign(key=1).merge(
        pd.DataFrame({"night_date": dates, "key": 1}), on="key"
    ).drop(columns="key"))

    allocations = pd.Series(0.0, index=orders.index)
    night_pool = orders.loc[night_since_launch].copy()

    for row in calendar.itertuples(index=False):
        store_id = row.store_id
        city = row.city
        date = pd.Timestamp(row.night_date)
        mask = night_pool.index[
            (night_pool["store_id"] == store_id)
            & (night_pool["order_date"] == date)
        ]
        if len(mask) > 0:
            allocations.loc[mask] = allocations.loc[mask] + night_store_cost / len(mask)
            continue

        city_mask = night_pool.index[
            (night_pool["city"] == city)
        ]
        if len(city_mask) > 0:
            allocations.loc[city_mask] = allocations.loc[city_mask] + night_store_cost / len(city_mask)
        else:
            network_mask = night_pool.index
            if len(network_mask) > 0:
                allocations.loc[network_mask] = allocations.loc[network_mask] + night_store_cost / len(network_mask)

    orders["night_store_cost_allocated"] = allocations
    orders["contribution_margin"] = (
        orders["net_revenue"] - orders["rider_cost"]
        - orders["packaging_cost"] - orders["night_store_cost_allocated"]
    )
    orders["gross_gmv"] = orders["gmv"]
    orders["discount_amount"] = orders["discount"]
    orders["delivery_fee_revenue"] = orders["delivery_fee"]
    orders["net_gmv"] = orders["net_gmv"]

    orders.to_csv(processed / "orders_with_economics.csv", index=False)

    calendar.to_csv(processed / "eligible_store_night_calendar.csv", index=False)
    reconciliation = {
        "calendar_store_nights": int(len(calendar)),
        "expected_night_store_cost": float(len(calendar) * night_store_cost),
        "allocated_night_store_cost": float(allocations.sum()),
        "cost_difference": float(len(calendar) * night_store_cost - allocations.sum()),
        "night_orders_since_launch": int(night_since_launch.sum()),
        "night_store_cost_per_night_order": float(allocations[night_since_launch].sum() / night_since_launch.sum())
            if night_since_launch.sum() else 0.0,
    }
    pd.Series(reconciliation).to_csv(audit_dir / "cost_reconciliation.csv")
    return reconciliation


if __name__ == "__main__":
    import sys
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(".").resolve()
    print(json.dumps(build_unit_economics(root), indent=2))
