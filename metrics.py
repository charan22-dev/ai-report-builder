"""Step 2: calculate every number with SQL. The AI never does maths."""
import duckdb
import pandas as pd

WEEKLY_SQL = """
SELECT week_start,
       SUM(amount)                                               AS net_sales,
       SUM(amount) FILTER (WHERE quantity > 0)                   AS gross_sales,
       COALESCE(-SUM(amount) FILTER (WHERE quantity < 0), 0)     AS returns_value,
       COUNT(DISTINCT order_id) FILTER (WHERE quantity > 0)      AS orders,
       COUNT(DISTINCT customer) FILTER (WHERE quantity > 0 AND customer <> '') AS customers
FROM sales
GROUP BY week_start
ORDER BY week_start
"""

# Net sales for each product (or region) this week and last week, side by side.
COMPARE_SQL = """
SELECT {column} AS name,
       COALESCE(SUM(amount) FILTER (WHERE week_start = $week), 0)                      AS this_week,
       COALESCE(SUM(amount) FILTER (WHERE week_start = $week - INTERVAL 7 DAY), 0)     AS last_week,
       this_week - last_week                                                          AS change
FROM sales
WHERE {column} <> ''
GROUP BY {column}
ORDER BY this_week DESC, name
"""

# Single lines worth 10% or more of the week's gross sales can distort every number.
BIG_LINES_SQL = """
SELECT order_id, product, quantity, amount
FROM sales
WHERE week_start = $week
  AND ABS(amount) >= 0.10 * (SELECT SUM(amount) FROM sales WHERE week_start = $week AND quantity > 0)
ORDER BY date
"""


def build(sales: pd.DataFrame, week) -> dict:
    week = pd.Timestamp(week)
    db = duckdb.connect()
    db.register("sales", sales)
    ask = lambda sql: db.execute(sql, {"week": week.to_pydatetime()}).df()
    weekly = db.execute(WEEKLY_SQL).df()
    weekly["avg_order"] = weekly["gross_sales"] / weekly["orders"].where(weekly["orders"] > 0)
    weekly["return_rate"] = 100 * weekly["returns_value"] / weekly["gross_sales"]
    return {
        "week": week,
        # Partial if the data starts after this week began, or stops before its last day.
        "partial": sales["date"].max() < week + pd.Timedelta(days=6) or sales["date"].min() >= week + pd.Timedelta(days=1),
        "last_day": min(sales["date"].max().normalize(), week + pd.Timedelta(days=6)),
        "weekly": weekly,
        "products": ask(COMPARE_SQL.format(column="product")),
        "regions": ask(COMPARE_SQL.format(column="region")),
        "big_lines": ask(BIG_LINES_SQL),
    }


def make_facts(report: dict) -> dict:
    """The only information the AI is given. Each fact has an id the AI must cite."""
    weekly = report["weekly"].set_index("week_start")
    now = weekly.loc[report["week"]]
    before_week = report["week"] - pd.Timedelta(days=7)
    before = weekly.loc[before_week] if before_week in weekly.index else None

    facts = {}

    def add(key, label, value, unit):
        if pd.notna(value):
            facts[key] = {"label": label, "value": round(float(value), 2), "unit": unit}

    for key, label, unit in [
        ("net_sales", "Net sales (sales minus returns)", "money"),
        ("orders", "Orders", "count"),
        ("avg_order", "Average order value", "money"),
        ("customers", "Known customers who bought", "count"),
        ("return_rate", "Returns as a share of gross sales", "percent"),
    ]:
        if key == "customers" and now["customers"] == 0:
            continue  # the file has no customer column
        add(key, label, now[key], unit)
        if before is not None:
            add(f"{key}_last_week", f"{label}, previous week", before[key], unit)
            if key == "return_rate":
                add("return_rate_change", f"{label}, change in percentage points", now[key] - before[key], "points")
            elif before[key] > 0:
                add(f"{key}_change", f"{label}, change vs previous week", 100 * (now[key] / before[key] - 1), "change")

    products = report["products"]
    for i, row in enumerate(products[products["this_week"] > 0].head(3).itertuples(), 1):
        add(f"product_{i}", f"Net sales of {row.name}", row.this_week, "money")
        facts[f"product_{i}"]["name"] = row.name
    regions = report["regions"]
    if len(regions) > 1:
        top = regions.iloc[0]
        add("top_region_share", f"{top['name']} share of net sales", 100 * top["this_week"] / now["net_sales"], "percent")
        facts["top_region_share"]["name"] = top["name"]
    if before is not None:
        for key, row in [("biggest_gain", products.loc[products["change"].idxmax()]),
                         ("biggest_drop", products.loc[products["change"].idxmin()])]:
            add(key, f"Change in net sales of {row['name']} vs previous week", row["change"], "money_change")
            facts[key]["name"] = row["name"]
    return facts


def show(value, unit, currency="₹") -> str:
    """Format one number for people."""
    if unit in ("money", "money_change"):
        return f"{currency}{abs(value):,.0f}"
    if unit == "count":
        return f"{value:,.0f}"
    if unit == "points":
        return f"{abs(value):.1f} points"
    return f"{abs(value):.1f}%"
