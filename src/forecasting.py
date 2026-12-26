from pathlib import Path
import pandas as pd
import numpy as np


LAUNCH = pd.Timestamp("2026-09-28 00:00:00")


def mae(y, p):
    return float(np.mean(np.abs(np.asarray(y) - np.asarray(p))))


def rmse(y, p):
    return float(np.sqrt(np.mean((np.asarray(y) - np.asarray(p)) ** 2)))


def build_forecast(root: Path):
    processed = root / "data" / "processed"
    output = root / "outputs"
    output.mkdir(parents=True, exist_ok=True)
    orders = pd.read_csv(processed / "orders_with_economics.csv", parse_dates=["created_at"])
    night = orders.loc[(orders["created_at"] >= LAUNCH) & orders["is_night"]].copy()
    end = night["created_at"].max().normalize()
    daily = night.set_index("created_at").resample("D").size().reindex(
        pd.date_range(LAUNCH.normalize(), end, freq="D"), fill_value=0
    ).rename("night_orders")

    # Rolling-origin validation: weekly holdout where possible.
    if len(daily) >= 21:
        train = daily.iloc[:-14]
        test = daily.iloc[-14:]
    else:
        train = daily.iloc[:-7]
        test = daily.iloc[-7:]
    naive = test.shift(7).fillna(train.iloc[-7:].mean()).to_numpy()
    baseline_mae = mae(test.to_numpy(), naive)
    baseline_rmse = rmse(test.to_numpy(), naive)

    full_naive = daily.shift(7).iloc[-7:].reindex(daily.index[-7:])
    residuals = daily.iloc[7:] - daily.shift(7).iloc[7:]
    residual_std = float(residuals.std(ddof=1)) if len(residuals) > 1 else 0.0

    future_dates = pd.date_range(end + pd.Timedelta(days=1), periods=28, freq="D")
    forecast_values = []
    for i, date in enumerate(future_dates):
        lag = date - pd.Timedelta(days=7)
        if lag in daily.index:
            value = float(daily.loc[lag])
        else:
            value = float(daily.iloc[-7:].mean())
        forecast_values.append(max(0.0, value))

    forecast = pd.DataFrame({
        "date": future_dates,
        "forecast_night_orders": forecast_values,
        "lower_95": np.maximum(0, np.asarray(forecast_values) - 1.96 * residual_std),
        "upper_95": np.asarray(forecast_values) + 1.96 * residual_std,
        "method": "seasonal_naive_7d",
    })
    forecast.to_csv(output / "night_demand_forecast.csv", index=False)
    pd.DataFrame([{
        "method": "seasonal_naive_7d",
        "validation_mae": baseline_mae,
        "validation_rmse": baseline_rmse,
        "residual_std": residual_std,
        "post_launch_days": len(daily),
    }]).to_csv(output / "forecast_validation.csv", index=False)
    return forecast


if __name__ == "__main__":
    import sys
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(".").resolve()
    print(build_forecast(root).to_string(index=False))
