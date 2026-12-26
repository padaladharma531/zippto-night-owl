from pathlib import Path
import json
from src.data_cleaning import clean_project
from src.unit_economics import build_unit_economics
from src.business_questions import build_answers
from src.experiment_analysis import build_experiment
from src.customer_analysis import build_customer_analysis
from src.forecasting import build_forecast


def main():
    root = Path(__file__).resolve().parents[1]
    cleaning = clean_project(root)
    economics = build_unit_economics(root)
    answers = build_answers(root)
    experiment, experiment_summary = build_experiment(root)
    customers = build_customer_analysis(root)
    forecast = build_forecast(root)
    print(json.dumps({
        "cleaning": cleaning,
        "economics": economics,
        "experiment_summary": experiment_summary,
    }, indent=2))


if __name__ == "__main__":
    main()
