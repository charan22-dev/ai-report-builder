import csv
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from checker import check_sentence
from clean import NON_PRODUCT, clean, day_comes_first, guess_columns, read_csv, to_number
from metrics import build, make_facts
from summary import write_with_ai

SAMPLE = ROOT / "sample_data" / "online_retail_nov_dec_2011.csv"


@pytest.fixture(scope="module")
def sales():
    raw = read_csv(SAMPLE.read_bytes())
    return clean(raw, guess_columns(raw.columns))[0]


def test_net_sales_match_a_separate_calculation(sales):
    """Recalculate with plain Python: no pandas, no SQL, exact decimals."""
    totals, orders, seen = {}, {}, set()
    with open(SAMPLE, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            row = tuple(r.values())
            price = Decimal(r["UnitPrice"])
            if row in seen or price <= 0 or NON_PRODUCT.match(r["Description"].strip()):
                continue
            seen.add(row)
            day = datetime.strptime(r["InvoiceDate"], "%m/%d/%Y %H:%M").date()
            week = day - timedelta(days=day.weekday())
            totals[week] = totals.get(week, 0) + int(r["Quantity"]) * price
            if int(r["Quantity"]) > 0:
                orders.setdefault(week, set()).add(r["InvoiceNo"])
    weekly = build(sales, sales["week_start"].max())["weekly"]
    assert len(weekly) == len(totals) == 4
    for row in weekly.itertuples():
        assert row.net_sales == pytest.approx(float(totals[row.week_start.date()]), abs=0.01)
        assert row.orders == len(orders[row.week_start.date()])


def test_cancelled_bulk_order_nets_to_zero_and_is_flagged(sales):
    report = build(sales, "2011-12-05")
    assert report["partial"]
    big = report["big_lines"]
    assert list(big["quantity"]) == [80995, -80995]
    assert big["amount"].sum() == 0


def test_cleaning_log_adds_up():
    raw = read_csv(SAMPLE.read_bytes())
    _, log, _ = clean(raw, guess_columns(raw.columns))
    assert log["rows"].iloc[:-1].sum() == log["rows"].iloc[-1]
    assert log["value"].iloc[:-1].sum() == pytest.approx(log["value"].iloc[-1])


def test_numbers():
    got = to_number(pd.Series(["₹1,23,456.50", "(500)", "Rs. 99", "$1,000", "-3", "n/a", ""]))
    assert list(got[:5]) == [123456.5, -500, 99, 1000, -3] and got[5:].isna().all()


def test_date_order():
    assert day_comes_first(pd.Series(["25/12/2026"])) is True
    assert day_comes_first(pd.Series(["12/25/2026"])) is False
    assert day_comes_first(pd.Series(["03/04/2026"])) is None
    assert day_comes_first(pd.Series(["2026-12-25"])) is False


def test_messy_indian_file():
    text = ("Bill No;Bill Date;Item Name;Qty;Rate;Party Name\n"
            "1;14/12/2026;Steel  Rod;10;₹1,200.00;Asha Traders\n"
            "1;14/12/2026;Steel  Rod;10;₹1,200.00;Asha Traders\n"
            "2;15/12/2026;Steel Rod;-2;₹1,200.00;Asha Traders\n"
            "3;16/12/2026;Freight;1;500;Asha Traders\n"
            "4;bad date;Bolt;1;10;B\n")
    raw = read_csv(text.encode("utf-8-sig"))
    sales, _, _ = clean(raw, guess_columns(raw.columns))
    assert sales["amount"].tolist() == [12000, -2400]
    facts = make_facts(build(sales, sales["week_start"].max()))
    assert facts["net_sales"]["value"] == 9600 and facts["return_rate"]["value"] == 20
    assert "net_sales_change" not in facts  # there is no previous week


FACTS = {
    "net_sales": {"label": "", "value": 319874.99, "unit": "money"},
    "net_sales_change": {"label": "", "value": -4.21, "unit": "change"},
    "product_1": {"label": "", "value": 500.0, "unit": "money", "name": "SET OF 3 CAKE TINS"},
}


@pytest.mark.parametrize("text, cited, ok", [
    ("Net sales were £319,875, down 4.2%.", ["net_sales", "net_sales_change"], True),
    ("Net sales were £320k.", ["net_sales"], True),
    ("SET OF 3 CAKE TINS sold £500.", ["product_1"], True),
    ("Net sales were £329,875.", ["net_sales"], False),
    ("Net sales were up 4.2%.", ["net_sales", "net_sales_change"], False),
    ("Net sales were £500.", ["net_sales"], False),
    ("Net sales fell because of rain.", ["net_sales_change"], False),
    ("Net sales nearly doubled.", ["net_sales"], False),
    ("Net sales were £319,875.", ["made_up"], False),
])
def test_checker(text, cited, ok):
    assert (check_sentence({"text": text, "facts": cited}, FACTS) == []) is ok


MORE_FACTS = {
    **FACTS,
    "orders": {"label": "", "value": 663.0, "unit": "count"},
    "orders_change": {"label": "", "value": 3.1, "unit": "change"},
    "return_rate": {"label": "", "value": 2.4, "unit": "percent"},
}

# Net sales FELL 4.2% in these facts, and nothing in them says why.
BAD_WORDING = [
    "Net sales surged 4.2%.",
    "Net sales soared by 4.2%.",
    "Net sales rebounded 4.2%.",
    "Net sales changed by +4.2%.",
    "Net sales moved 4.2%.",
    "Net sales did not fall, down 4.2%.",
    "Net sales were £319,875, an improvement of 4.2%.",
    "Net sales fell 4.2%, reflecting weak demand.",
    "Net sales fell 4.2% as customers stayed home.",
    "Net sales fell 4.2% after the holidays.",
    "Net sales fell 4.2% on returns.",
    "Net sales fell 4.2% amid strong competition.",
    "Bad weather: net sales fell 4.2%.",
    "Net sales fell 4.2%, so cut prices.",
    "Net sales fell by a fifth.",
]


@pytest.mark.parametrize("text", BAD_WORDING)
def test_wrong_direction_or_cause_is_blocked_however_it_is_worded(text):
    assert check_sentence({"text": text, "facts": ["net_sales", "net_sales_change"]}, MORE_FACTS)


@pytest.mark.parametrize("text, cited", [
    ("Orders fell 4.2%.", ["net_sales_change"]),  # right number, wrong metric name
    ("Net sales rose 3.1% while orders fell 4.2%.", ["net_sales_change", "orders_change"]),  # swapped
])
def test_change_on_the_wrong_metric_is_blocked(text, cited):
    assert check_sentence({"text": text, "facts": cited}, MORE_FACTS)


@pytest.mark.parametrize("text, cited", [
    ("Net sales were £319,875 this week, down 4.2% on the previous week.", ["net_sales", "net_sales_change"]),
    ("Net sales fell by 4.2% to £319,875.", ["net_sales", "net_sales_change"]),
    ("Net sales decreased 4.2% compared with last week.", ["net_sales_change"]),
    ("Net sales were 4.2% lower than the previous week.", ["net_sales_change"]),
    ("Orders rose 3.1% to 663.", ["orders", "orders_change"]),
    ("There were 663 orders, an increase of 3.1%.", ["orders", "orders_change"]),
    ("Returns were 2.4% of gross sales.", ["return_rate"]),
    ("The top product was SET OF 3 CAKE TINS with net sales of £500.", ["product_1"]),
    ("Next, check SET OF 3 CAKE TINS, the best seller at £500.", ["product_1"]),
])
def test_plain_correct_sentences_still_pass(text, cited):
    assert check_sentence({"text": text, "facts": cited}, MORE_FACTS) == []


def fake_claude(monkeypatch, blocks, stop_reason="end_turn"):
    """Replace the real AI with one that gives this reply, and record what it was asked."""
    import anthropic
    from types import SimpleNamespace

    asked = {}

    class Fake:
        def __init__(self, **_):
            self.messages = self

        def create(self, **request):
            asked.update(request)
            return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(**b) for b in blocks])

    monkeypatch.setattr(anthropic, "Anthropic", Fake)
    return asked


def test_ai_reply_is_forced_into_a_fixed_shape(monkeypatch):
    reply = '{"sentences": [{"text": "Net sales were £319,875.", "facts": ["net_sales"]}]}'
    asked = fake_claude(monkeypatch, [{"type": "thinking", "thinking": "..."}, {"type": "text", "text": reply}])
    assert write_with_ai(FACTS, "£", "key") == [{"text": "Net sales were £319,875.", "facts": ["net_sales"]}]
    sentence = asked["output_config"]["format"]["schema"]["properties"]["sentences"]["items"]
    assert sentence["properties"]["facts"]["items"]["enum"] == list(FACTS)  # it can't cite a fact that doesn't exist


def test_ai_reply_that_was_cut_off_says_so(monkeypatch):
    fake_claude(monkeypatch, [], stop_reason="max_tokens")
    with pytest.raises(ValueError, match="max_tokens"):
        write_with_ai(FACTS, "£", "key")


REAL_AI_FACTS = {
    **MORE_FACTS,
    "return_rate_change": {"label": "", "value": 34.7, "unit": "points"},
    "avg_order": {"label": "", "value": 491.0, "unit": "money"},
    "top_region_share": {"label": "", "value": 85.9, "unit": "percent", "name": "United Kingdom"},
}


@pytest.mark.parametrize("text, cited, ok", [
    # Good sentences the real AI wrote that were blocked for one harmless word.
    ("This week is incomplete, but net sales were £319,875.", ["net_sales"], True),
    ("SET OF 3 CAKE TINS is worth checking next at £500.", ["product_1"], True),
    ("Net sales were £319,875 so far.", ["net_sales"], True),
    ("Average order value was £491.", ["avg_order"], True),
    # "so" states a cause.
    ("Returns rose 34.7 points, so net sales were £319,875.", ["return_rate_change", "net_sales"], False),
    # The reader can't tell what "it" is.
    ("It is the top region, with a share of 85.9%.", ["top_region_share"], False),
    ("United Kingdom is the top region, with a share of 85.9%.", ["top_region_share"], True),
])
def test_lessons_from_the_first_real_ai_summaries(text, cited, ok):
    assert (check_sentence({"text": text, "facts": cited}, REAL_AI_FACTS) == []) is ok
