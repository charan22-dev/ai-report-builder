"""Step 5: write the report as one HTML file that opens anywhere and prints cleanly."""
from html import escape

import pandas as pd

from metrics import show

STYLE = """body{font:16px/1.5 system-ui,sans-serif;max-width:800px;margin:40px auto;padding:0 20px;color:#1d2733}
h1{margin-bottom:0}.cards{display:flex;flex-wrap:wrap;gap:12px;margin:24px 0}
.card{flex:1 1 130px;border:1px solid #d5dde5;border-radius:6px;padding:12px}.card b{display:block;font-size:22px}
small{color:#5a6875}table{border-collapse:collapse;width:100%}th,td{padding:6px 8px;border-bottom:1px solid #d5dde5;text-align:right}
th:first-child,td:first-child{text-align:left}"""


def table(rows, headers):
    body = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in row) + "</tr>" for row in rows)
    return "<table><tr>" + "".join(f"<th>{escape(h)}</th>" for h in headers) + f"</tr>{body}</table>"


def to_html(report, facts, sentences, log, currency) -> str:
    cards = ""
    for key in ["net_sales", "orders", "avg_order", "customers", "return_rate"]:
        if key in facts:
            change = facts.get(f"{key}_change")
            note = ""
            if change:
                note = f"{change['value']:+.1f}{' points' if change['unit'] == 'points' else '%'} vs previous week"
            value = show(facts[key]["value"], facts[key]["unit"], currency)
            cards += f"<div class=card><small>{escape(facts[key]['label'])}</small><b>{escape(value)}</b><small>{note}</small></div>"
    end = report["week"] + pd.Timedelta(days=6)
    partial = f"<p><b>Incomplete week:</b> data runs to {report['last_day']:%d %b %Y}.</p>" if report["partial"] else ""
    big = ""
    if len(report["big_lines"]):
        big = "<h2>Check these large lines</h2>" + table(
            [(r.product, r.order_id, f"{r.quantity:,.0f}", f"{r.amount:,.2f}") for r in report["big_lines"].itertuples()],
            ["Product", "Order", "Quantity", "Value"])
    products = table([(r.name, f"{r.this_week:,.0f}", f"{r.last_week:,.0f}", f"{r.change:+,.0f}")
                      for r in report["products"].head(10).itertuples(index=False)],
                     ["Product", "This week", "Previous week", "Change"])
    cleaned = table([(r.step, f"{r.rows:,}", f"{r.value:,.2f}") for r in log.itertuples()], ["Cleaning step", "Rows", "Value"])
    return (f"<!DOCTYPE html><html lang=en><meta charset=utf-8><title>Weekly sales report</title><style>{STYLE}</style>"
            f"<h1>Weekly sales report</h1><small>{report['week']:%d %b %Y} to {end:%d %b %Y}</small>{partial}"
            f"<div class=cards>{cards}</div><h2>Summary</h2><ul>"
            + "".join(f"<li>{escape(s['text'])}</li>" for s in sentences)
            + f"</ul>{big}<h2>Top 10 products by net sales</h2>{products}<h2>How the data was cleaned</h2>{cleaned}</html>")
