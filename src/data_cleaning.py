from pathlib import Path
import json
import pandas as pd
import numpy as np


CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}
LAUNCH = pd.Timestamp("2026-09-28 00:00:00")


def canonical_city(value):
    if pd.isna(value):
        return value
    key = str(value).strip().lower()
    return CITY_MAP.get(key, str(value).strip())


def parse_ist(created_at, source_system):
    text = created_at.astype(str).str.strip()
    is_z = text.str.endswith("Z", na=False)
    parsed = pd.Series(pd.NaT, index=text.index, dtype="datetime64[ns]")
    utc_mask = (source_system.astype(str).str.lower() == "legacy_pos") | is_z
    parsed[utc_mask] = pd.to_datetime(text[utc_mask].str.replace("Z$", "", regex=True),
                                      format="mixed", errors="coerce", utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    parsed[~utc_mask] = pd.to_datetime(text[~utc_mask], format="mixed", errors="coerce")
    return parsed


def clean_project(root: Path):
    raw_dir = root / "data" / "raw"
    processed_dir = root / "data" / "processed"
    audit_dir = root / "data" / "audit"
    processed_dir.mkdir(parents=True, exist_ok=True)
    audit_dir.mkdir(parents=True, exist_ok=True)

    orders = pd.read_csv(raw_dir / "orders.csv")
    customers = pd.read_csv(raw_dir / "customers.csv")
    stores = pd.read_csv(raw_dir / "stores.csv")
    riders = pd.read_csv(raw_dir / "riders.csv")
    assignments = pd.read_csv(raw_dir / "experiment_assignment.csv")

    raw_count = len(orders)
    utc_count = int((orders["source_system"].astype(str).str.lower() == "legacy_pos").sum())
    raw_exact_duplicate_count = int(orders.duplicated().sum())
    audit = []

    def add_issue(name, affected, logic, method, before, after, impact):
        audit.append({
            "issue_name": name, "rows_affected": affected, "detection_logic": logic,
            "cleaning_method": method, "before_count": before, "after_count": after,
            "business_impact": impact,
        })

    rejected = pd.DataFrame(columns=orders.columns)

    test_mask = orders["is_test"].fillna(False).astype(bool)
    test_rows = orders.loc[test_mask].copy()
    orders = orders.loc[~test_mask].copy()
    rejected = pd.concat([rejected, test_rows], ignore_index=True)
    add_issue("Test orders", len(test_rows), "is_test == true", "Removed",
              raw_count, len(orders), "Prevents synthetic test activity from affecting metrics")

    exact_dupes = orders.duplicated()
    exact_count = raw_exact_duplicate_count
    duplicate_rows = orders.loc[exact_dupes].copy()
    orders = orders.loc[~exact_dupes].copy()
    rejected = pd.concat([rejected, duplicate_rows], ignore_index=True)
    add_issue("Exact duplicate order rows", exact_count,
              "pandas duplicated() across every order column", "Removed subsequent exact row",
              raw_count - len(test_rows), len(orders),
              "Prevents duplicate GMV and order counts")

    city_before = len(orders)
    orders["city"] = orders["city"].map(canonical_city)
    add_issue("Inconsistent city spellings", int(orders["city"].isna().sum()),
              "City variants: Bombay/mumbai/Bangalore/BLR/Gurgaon/Hyd",
              "Mapped to canonical Bengaluru, Mumbai, Gurugram, Hyderabad",
              city_before, len(orders), "Required city ranking and allocation consistency")

    invalid_status = ~orders["status"].isin(["DELIVERED", "REFUNDED", "CANCELLED"])
    invalid_status_rows = orders.loc[invalid_status].copy()
    orders = orders.loc[~invalid_status].copy()
    rejected = pd.concat([rejected, invalid_status_rows], ignore_index=True)
    add_issue("Invalid order statuses", len(invalid_status_rows),
              "Status outside DELIVERED, REFUNDED, CANCELLED",
              "Rejected", len(orders) + len(invalid_status_rows), len(orders),
              "Only recognized lifecycle states enter analysis")

    invalid_id = orders["order_id"].isna() | (orders["order_id"].astype(str).str.strip() == "")
    invalid_id_rows = orders.loc[invalid_id].copy()
    orders = orders.loc[~invalid_id].copy()
    rejected = pd.concat([rejected, invalid_id_rows], ignore_index=True)
    add_issue("Missing order IDs", len(invalid_id_rows), "order_id is null or blank",
              "Rejected", len(orders) + len(invalid_id_rows), len(orders),
              "Cannot reconcile refunds or deduplicate safely")

    # Canonical timestamp conversion. legacy_pos values are UTC; app values are IST.
    orders["created_at"] = parse_ist(orders["created_at"], orders["source_system"])
    bad_time = orders["created_at"].isna()
    bad_time_rows = orders.loc[bad_time].copy()
    orders = orders.loc[~bad_time].copy()
    rejected = pd.concat([rejected, bad_time_rows], ignore_index=True)
    add_issue("Mixed/incorrect timestamps", int(bad_time.sum()),
              "UTC/IST source parsing and format validation",
              "Converted UTC legacy_pos timestamps to Asia/Kolkata; app values treated as IST",
              len(orders) + len(bad_time_rows), len(orders),
              "Ensures correct night/day classification")

    numeric_cols = ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]
    for col in numeric_cols:
        orders[col] = pd.to_numeric(orders[col], errors="coerce")
    invalid_money = (
        orders["gmv"].isna() | orders["discount"].isna() | orders["delivery_fee"].isna()
        | (orders["gmv"] < 0) & (orders["status"] != "REFUNDED")
        | (orders["gmv"] > 0) & (orders["status"] == "REFUNDED")
        | (orders["discount"] < 0) | (orders["delivery_fee"] < 0)
    )
    invalid_money_rows = orders.loc[invalid_money].copy()
    orders = orders.loc[~invalid_money].copy()
    rejected = pd.concat([rejected, invalid_money_rows], ignore_index=True)
    add_issue("Invalid monetary values", len(invalid_money_rows),
              "Null values, negative non-refund GMV, positive refund GMV, negative discounts or fees",
              "Rejected invalid records", len(orders) + len(invalid_money_rows), len(orders),
              "Protects net GMV and margin calculations")

    # Refund rows use suffixed IDs. Aggregate their absolute GMV by original order ID.
    refund_mask = orders["status"].eq("REFUNDED")
    refunds = orders.loc[refund_mask].copy()
    refunds["original_order_id"] = refunds["order_id"].astype(str).str.replace(r"-R$", "", regex=True)
    refund_gmv = refunds.groupby("original_order_id", as_index=False)["gmv"].agg(lambda s: abs(s.sum()))
    refund_gmv.columns = ["order_id", "refund_gmv"]

    refund_duplicate_mask = refunds.duplicated(subset=["order_id"], keep="first")
    refund_duplicate_rows = refunds.loc[refund_duplicate_mask]
    if len(refund_duplicate_rows):
        refunds = refunds.loc[~refund_duplicate_mask]
        rejected = pd.concat([rejected, refund_duplicate_rows], ignore_index=True)
        add_issue("Duplicate refund rows", len(refund_duplicate_rows),
                  "Multiple REFUNDED rows with the same refund order_id",
                  "Aggregated GMV once in refund table",
                  len(refunds) + len(refund_duplicate_rows), len(refunds),
                  "Prevents double-counting partial or repeated refund records")

    cancelled_rows = orders.loc[orders["status"].eq("CANCELLED")].copy()
    refund_reconciliation_rows = orders.loc[orders["status"].eq("REFUNDED")].copy()
    if len(cancelled_rows):
        rejected = pd.concat([rejected, cancelled_rows], ignore_index=True)
        add_issue("Cancelled orders excluded from delivered metrics", len(cancelled_rows),
                      "Status == CANCELLED",
                      "Excluded from delivered order table; retained in rejected records",
                      len(orders), len(orders) - len(cancelled_rows),
                      "Cancelled transactions are not delivered revenue")
    if len(refund_reconciliation_rows):
        rejected = pd.concat([rejected, refund_reconciliation_rows], ignore_index=True)
        add_issue("Refund negative rows reconciled", len(refund_reconciliation_rows),
                  "Status == REFUNDED and order_id ends in -R",
                  "Matched to original order ID and represented as refund_gmv, not delivered GMV",
                  len(orders), len(orders) - len(refund_reconciliation_rows),
                  "Avoids double counting refund amounts as original delivered transactions")

    # Duplicate order IDs: canonicalize and keep one lifecycle record.
    delivered = orders.loc[orders["status"].eq("DELIVERED")].copy()
    before_dup_ids = delivered["order_id"].duplicated(keep=False).sum()
    conflicted = delivered.groupby("order_id").filter(
        lambda g: g[["city", "created_at", "source_system"]].nunique().gt(1).any()
    )
    conflicted_count = int(len(conflicted))
    duplicate_id_mask = delivered.duplicated(subset=["order_id"], keep="first")
    duplicate_id_rows = delivered.loc[duplicate_id_mask].copy()
    delivered = delivered.loc[~duplicate_id_mask].copy()
    rejected = pd.concat([rejected, duplicate_id_rows], ignore_index=True)
    add_issue("Duplicate/conflicting order IDs", int(duplicate_id_mask.sum()),
              "Repeated order_id in delivered records, followed by canonical city/time fields",
              "Kept first valid record and rejected subsequent duplicate ID",
              before_dup_ids, len(delivered),
              "One transaction per order_id for GMV and counts")

    broken_customer = ~delivered["customer_id"].isin(customers["customer_id"])
    broken_customer_rows = delivered.loc[broken_customer].copy()
    delivered = delivered.loc[~broken_customer].copy()
    rejected = pd.concat([rejected, broken_customer_rows], ignore_index=True)
    add_issue("Broken customer foreign keys", len(broken_customer_rows),
              "customer_id absent from customers.csv",
              "Rejected", len(delivered) + len(broken_customer_rows), len(delivered),
              "Prevents orphan customer records")

    broken_store = ~delivered["store_id"].isin(stores["store_id"])
    broken_store_rows = delivered.loc[broken_store].copy()
    delivered = delivered.loc[~broken_store].copy()
    rejected = pd.concat([rejected, broken_store_rows], ignore_index=True)
    add_issue("Broken store foreign keys", len(broken_store_rows),
              "store_id absent from stores.csv", "Rejected",
              len(delivered) + len(broken_store_rows), len(delivered),
              "Protects store and cost calendar joins")

    broken_rider = ~delivered["rider_id"].isin(riders["rider_id"])
    broken_rider_rows = delivered.loc[broken_rider].copy()
    delivered = delivered.loc[~broken_rider].copy()
    rejected = pd.concat([rejected, broken_rider_rows], ignore_index=True)
    add_issue("Broken rider foreign keys", len(broken_rider_rows),
              "rider_id absent from riders.csv", "Rejected",
              len(delivered) + len(broken_rider_rows), len(delivered),
              "Protects rider cost joins")

    # Merge refund values back to original delivered orders.
    delivered = delivered.merge(refund_gmv, on="order_id", how="left")
    delivered["refund_gmv"] = delivered["refund_gmv"].fillna(0.0)
    delivered["refund_gmv"] = delivered["refund_gmv"].clip(lower=0)
    delivered["net_gmv"] = (delivered["gmv"] - delivered["refund_gmv"]).clip(lower=0)
    delivered["is_night"] = delivered["created_at"].dt.hour.between(0, 3)
    delivered["order_date"] = delivered["created_at"].dt.normalize()
    delivered["week"] = ((delivered["created_at"].dt.normalize() - pd.Timestamp("2026-08-03").normalize()).dt.days // 7 + 1).clip(upper=16)
    delivered["hour"] = delivered["created_at"].dt.hour

    audit_df = pd.DataFrame(audit)
    audit_df.to_csv(audit_dir / "data_quality_audit.csv", index=False)
    delivered.to_csv(processed_dir / "orders_cleaned.csv", index=False)
    rejected.to_csv(processed_dir / "rejected_records.csv", index=False)
    refunds.to_csv(processed_dir / "refunds_reconciled.csv", index=False)

    # Return a reconciliation summary for pipeline validation.
    return {
        "raw_rows": raw_count,
        "utc_rows": utc_count,
        "cleaned_delivered_orders": len(delivered),
        "exact_duplicate_rows_removed": exact_count,
        "duplicate_order_ids_removed": int(duplicate_id_mask.sum()),
        "refund_rows": len(refunds),
        "refund_gmv": float(refunds["gmv"].abs().sum()),
        "reconciled_refund_gmv": float(delivered["refund_gmv"].sum()),
        "rejected_rows": len(rejected),
    }


if __name__ == "__main__":
    import sys
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__cwd__ if False else ".").resolve()
    print(json.dumps(clean_project(root), indent=2))
