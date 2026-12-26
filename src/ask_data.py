import duckdb


PREDEFINED = {
    "orders": ("Delivered order count", "SELECT COUNT(*) AS value FROM orders"),
    "gmv": ("Net GMV", "SELECT ROUND(SUM(net_gmv),2) AS value FROM orders"),
    "margin": ("Total contribution margin", "SELECT ROUND(SUM(contribution_margin),2) AS value FROM orders"),
    "refunds": ("Refunded GMV", "SELECT ROUND(SUM(refund_gmv),2) AS value FROM orders"),
    "experiment": ("Night orders per assigned user",
                   "WITH nc AS (SELECT customer_id, COUNT(*) n FROM orders WHERE is_night GROUP BY customer_id), itt AS (SELECT a.experiment_group, COALESCE(n.n,0) n FROM assignments a LEFT JOIN nc n USING(customer_id)) SELECT experiment_group, AVG(n) AS value FROM itt GROUP BY experiment_group"),
}


def answer_question(question: str, con):
    q = question.lower()
    key = "orders"
    if "gmv" in q or "revenue" in q:
        key = "gmv"
    elif "margin" in q or "profit" in q:
        key = "margin"
    elif "refund" in q:
        key = "refunds"
    elif "experiment" in q or "free delivery" in q or "control" in q:
        key = "experiment"
    label, sql = PREDEFINED[key]
    return label, sql, con.execute(sql).fetchall()
