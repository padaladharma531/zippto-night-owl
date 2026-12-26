# Zippto Night Owl – Profitability & Growth Intelligence

## Project overview
An end-to-end analytics project for the profitability and growth of Zippto midnight-to-4 AM
delivery across Bengaluru, Mumbai, Gurugram and Hyderabad.

## Business objective
Determine whether night delivery should continue, optimize, expand or discontinue using
cleaned delivered orders, contribution economics and an assigned free-delivery experiment.

## Technology stack
Python, Pandas, NumPy, DuckDB, SciPy, Statsmodels, Plotly, Streamlit, Jupyter, ReportLab and Git.

## Dataset instructions
The supplied dataset is from the official competition URL. The archive is not committed.
Place the extracted raw CSV/JSON files in `data/raw/` and run:

```bash
python -m src.run_pipeline
```

## Installation
```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

## Architecture
- `src/data_cleaning.py`: profiling, cleaning and refund reconciliation
- `src/unit_economics.py`: net revenue and cost allocation
- `src/business_questions.py`: 12 answers and SQL/Python reconciliation
- `src/experiment_analysis.py`: intention-to-treat experiment
- `src/customer_analysis.py`: daytime/night behavior and cohorts
- `src/forecasting.py`: seasonal-naive demand forecast
- `src/ask_data.py`: read-only predefined analytical answers

## Key verified findings
Verified values are stored in `outputs/answer_table.csv`, `outputs/experiment_results.csv`
and `outputs/night_demand_forecast.csv`. The final CFO recommendation is optimization rather
than expansion until night contribution margins turn positive.

## Reports
- `reports/Zippto_Night_Owl_Report.pdf`
- `reports/CFO_memo.pdf`
- `reports/AI_judgment.md`

## Reproduction
```bash
python -m src.run_pipeline
python -m pytest -q tests/test_analysis.py
python src/generate_reports.py
streamlit run app.py
```

## AI assistance disclosure
AI assistance was used to generate and verify code, calculations and reports. SQL/Python
results are reconciled independently, and a development mistake was identified and corrected
through data checks. Public publication and deployment require human authorization.
