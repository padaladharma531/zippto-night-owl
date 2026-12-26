from pathlib import Path
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]


def test_cleaned_delivered_has_unique_ids():
    df = pd.read_csv(ROOT / "data" / "processed" / "orders_cleaned.csv")
    assert df["order_id"].is_unique
    assert len(df) == 316981


def test_night_boundary():
    df = pd.read_csv(ROOT / "data" / "processed" / "orders_cleaned.csv",
                     parse_dates=["created_at"])
    calculated = df["created_at"].dt.hour.between(0, 3)
    assert calculated.equals(df["is_night"])


def test_cost_reconciliation():
    reconciliation = pd.read_csv(ROOT / "data" / "audit" / "cost_reconciliation.csv",
                                 index_col=0)
    values = reconciliation.iloc[:, 0].to_dict()
    assert abs(values["cost_difference"]) < 0.01
    assert values["calendar_store_nights"] == 896


def test_twelve_answers_exist():
    answers = pd.read_csv(ROOT / "outputs" / "answer_table.csv")
    assert len(answers) == 12
    assert answers["question_number"].tolist() == list(range(1, 13))


def test_experiment_includes_all_assigned_users():
    assignments = pd.read_csv(ROOT / "data" / "raw" / "experiment_assignment.csv")
    summary = pd.read_csv(ROOT / "outputs" / "experiment_summary.csv")
    assert int(summary["assignment_free_delivery"].iloc[0] + summary["assignment_control"].iloc[0]) == len(assignments)
