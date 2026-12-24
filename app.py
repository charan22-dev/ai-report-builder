"""AI Report Builder: messy sales CSV in, checked weekly report out."""
import os
import time
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from checker import check
from clean import ALIASES, REQUIRED, clean, guess_columns, read_csv
from export import to_html
from metrics import build, make_facts, show
from summary import write_with_ai, write_with_template

# The app is public and every AI summary costs money, so both limits must have room before a paid call.
MAX_AI_PER_VISITOR = 5
MAX_AI_PER_DAY = 100

SAMPLE = Path(__file__).parent / "sample_data" / "online_retail_nov_dec_2011.csv"

st.set_page_config(page_title="AI Report Builder", page_icon="📊", layout="wide")
st.title("AI Report Builder")
st.write("Upload a messy sales CSV and get a weekly report. SQL calculates every number, AI writes the summary, "
         "and a checker compares each sentence with the data.")


def get_api_key():
    try:
        return st.secrets["ANTHROPIC_API_KEY"]
    except (KeyError, FileNotFoundError):
        return os.environ.get("ANTHROPIC_API_KEY")


# Cached so moving a widget doesn't re-clean the file or pay for the same AI summary twice.
cached_read = st.cache_data(read_csv, show_spinner="Reading the file…", max_entries=5)
cached_clean = st.cache_data(clean, show_spinner="Cleaning…", max_entries=5)


@st.cache_resource(ttl=86400)
def calls_today():
    """One counter shared by every visitor. It resets after 24 hours or when the app restarts."""
    return {"count": 0}


class LimitReached(Exception):
    pass


@st.cache_data(show_spinner="Writing the summary…", max_entries=200, ttl=86400)
def cached_ai(facts, currency, _key, partial):
    """Runs only for a summary nobody has asked for yet, so repeat views are free and don't count."""
    if st.session_state.get("ai_calls", 0) >= MAX_AI_PER_VISITOR or calls_today()["count"] >= MAX_AI_PER_DAY:
        raise LimitReached
    st.session_state["ai_calls"] = st.session_state.get("ai_calls", 0) + 1
    calls_today()["count"] += 1
    return write_with_ai(facts, currency, _key, partial)


with st.sidebar:
    upload = st.file_uploader("Sales CSV", type=["csv", "txt"])
    currency = st.selectbox("Currency", ["₹", "£", "$", "€"], index=0 if upload else 1)
    day_first = st.radio("If dates are unclear, read 03/04 as", ["3 April", "4 March"]) == "3 April"

if not upload:
    st.info("Showing sample data: real orders from a UK online shop, Nov–Dec 2011. Upload your own CSV in the sidebar.")

started = time.perf_counter()
try:
    raw = cached_read(upload.getvalue() if upload else SAMPLE.read_bytes())
    columns = guess_columns(raw.columns)
    with st.sidebar.expander("Columns", expanded=any(not columns[f] for f in REQUIRED)):
        options = [None, *raw.columns]
        for field in ALIASES:
            label = field.replace("_", " ").capitalize() + ("" if field in REQUIRED else " (optional)")
            columns[field] = st.selectbox(label, options, index=options.index(columns[field]),
                                          format_func=lambda c: c or "None")
    sales, log, warnings = cached_clean(raw, columns, day_first)
except (ValueError, pd.errors.ParserError) as error:
    st.error(str(error))
    st.stop()

for warning in warnings:
    st.warning(warning)

weeks = sorted(sales["week_start"].unique(), reverse=True)
complete = [i for i, w in enumerate(weeks) if w + pd.Timedelta(days=6) <= sales["date"].max()]
week = st.selectbox("Week", weeks, index=complete[0] if complete else 0,
                    format_func=lambda w: f"{w:%d %b %Y} to {w + pd.Timedelta(days=6):%d %b %Y}")

report = build(sales, week)
facts = make_facts(report)
if report["partial"]:
    st.warning(f"This week is incomplete: the data runs to {report['last_day']:%d %b}. Compare it with other weeks carefully.")

st.subheader("This week's numbers")
TITLES = {"net_sales": "Net sales", "orders": "Orders", "avg_order": "Average order", "customers": "Known customers",
          "return_rate": "Return rate"}
cards = [k for k in TITLES if k in facts]
for column, key in zip(st.columns(len(cards)), cards):
    change = facts.get(f"{key}_change")
    delta = None
    if change:
        delta = f"{change['value']:+.1f}" + (" points" if change["unit"] == "points" else "%")
    column.metric(TITLES[key], show(facts[key]["value"], facts[key]["unit"], currency), delta,
                  delta_color="inverse" if key == "return_rate" else "normal", help=facts[key]["label"])

st.subheader("Summary")
key = get_api_key()
writer = "Written by AI"
if key:
    try:
        sentences = cached_ai(facts, currency, key, report["partial"])
    except LimitReached:
        st.info("This demo has used its AI summaries for now, so this one comes from a template.")
        sentences, writer = write_with_template(facts, currency, report["partial"]), "Written from a template"
    except Exception as error:  # the report must still work if the AI call fails
        st.warning(f"The AI summary failed ({type(error).__name__}), so this one comes from a template.")
        sentences, writer = write_with_template(facts, currency, report["partial"]), "Written from a template"
else:
    sentences, writer = write_with_template(facts, currency, report["partial"]), "Written from a template (no API key set)"
results = check(sentences, facts)
passed = [r for r in results if not r["problems"]]
for result in results:
    if result["problems"]:
        st.error(f"{result['text']}\n\nBlocked: {'; '.join(result['problems'])}")
    else:
        st.markdown("- " + result["text"].replace("$", "\\$"))
st.caption(f"{writer}. {len(passed)} of {len(results)} sentences passed the check. Blocked sentences are left out of the download.")

if len(report["big_lines"]):
    st.warning("Single order lines worth 10% or more of this week's gross sales. Check these before trusting the week:")
    st.dataframe(report["big_lines"].rename(columns={"order_id": "Order", "product": "Product", "quantity": "Quantity", "amount": "Value"}),
                 hide_index=True)

left, right = st.columns([2, 3])
with left:
    st.subheader("Net sales by week")
    st.altair_chart(alt.Chart(report["weekly"]).mark_bar(color="#2f6f9f").encode(
        x=alt.X("yearmonthdate(week_start):O", title="Week starting", axis=alt.Axis(format="%d %b", labelAngle=0)),
        y=alt.Y("net_sales:Q", title=f"Net sales ({currency})"),
        tooltip=[alt.Tooltip("week_start:T", title="Week starting"), alt.Tooltip("net_sales:Q", format=",.0f")]))
with right:
    st.subheader("Top 10 products")
    top = report["products"].head(10).set_axis(["Product", "This week", "Last week", "Change"], axis=1)
    st.dataframe(top.style.format({c: "{:,.0f}" for c in top.columns[1:]}),
                 hide_index=True)

with st.expander("What was cleaned, and what it was worth"):
    st.dataframe(log.style.format({"rows": "{:,}", "value": "{:,.2f}"}), hide_index=True)

st.download_button("Download the report", to_html(report, facts, passed, log, currency),
                   f"weekly-report-{week:%Y-%m-%d}.html", "text/html", type="primary")
st.caption(f"Built in {time.perf_counter() - started:.1f} seconds from {len(raw):,} rows.")
