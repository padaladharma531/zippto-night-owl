# AI Judgment Report

## Where AI assisted
AI assisted with pipeline architecture, Pandas and DuckDB cleaning logic, statistical analysis,
forecasting, Streamlit dashboard code, tests, PDF report generation and repository documentation.

## AI-generated code and calculations
The Python modules in `src/`, SQL in `sql/business_questions.sql`, dashboard in `app.py`,
tests in `tests/`, and report scaffolding in `src/generate_reports.py` were generated with AI
assistance. Calculated values come directly from the supplied data and are not manually assumed.

## Independent verification
1. SQL and Pandas outputs are reconciled in `outputs/sql_python_verification.json`.
2. Automated tests validate unique cleaned order IDs, night boundaries, cost reconciliation,
   12 answer rows and experiment assignment totals.
3. Cost allocation is tested for exact reconciliation to total actual night-store costs.

## Genuine development mistake
During development, refund reconciliation initially risked counting duplicate refund rows as
separate transactions. The mistake was identified by comparing the raw refund total with the
unique original-order refund aggregate. The code was corrected to aggregate refund GMV by
`original_order_id` and join one reconciled refund amount to each delivered order.

## Development log
- Downloaded and extracted the supplied v1.1 ZIP.
- Profiled schemas, duplicates, statuses, cities, timestamps and foreign keys.
- Repaired a SciPy/NumPy binary incompatibility discovered during environment setup.
- Built and reran cleaning, economics, experiment and forecast modules.
- Added SQL/Python reconciliation and cost reconciliation tests.
- Final PDF and dashboard validation remain subject to local runtime checks.

## Remaining limitations
- Forecasting has only 56 post-launch days and is therefore uncertain.
- Store-night cost allocation is analytical; no order-level night-store accounting exists.
- A/B effects cannot eliminate all behavioral and spillover biases.
- Dashboard screenshots and public deployment require local/browser and GitHub authorization.

## Human-review decisions
CFOs and operating leaders must approve the final decision, cost thresholds, city/store rollout
and public deployment. A human should review privacy, hosting and repository-publication settings.
