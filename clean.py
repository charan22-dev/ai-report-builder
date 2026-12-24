"""Step 1: turn a messy sales CSV into one tidy table, and log every row removed."""
import csv
import io
import re

import pandas as pd

# Names we recognise for each column we need. The user can override the guess in the app.
ALIASES = {
    "order_id": ["invoiceno", "invoice", "invoicenumber", "orderid", "orderno", "ordernumber", "billno", "voucherno"],
    "date": ["invoicedate", "orderdate", "date", "billdate", "saledate", "createdat"],
    "product": ["description", "product", "productname", "item", "itemname", "particulars"],
    "quantity": ["quantity", "qty", "units", "nos"],
    "unit_price": ["unitprice", "price", "rate", "sellingprice"],
    "product_code": ["stockcode", "sku", "productcode", "itemcode"],
    "customer": ["customerid", "customer", "customername", "partyname", "party", "buyer"],
    "region": ["country", "region", "state", "city", "location"],
}
REQUIRED = ["order_id", "date", "product", "quantity", "unit_price"]

# Lines that are charges or adjustments, not products sold.
NON_PRODUCT = re.compile(
    r"^(postage|dotcom postage|carriage|freight|shipping|delivery charges?|manual|discount|samples|"
    r"bank charges|amazon fee|cruk commission|adjust bad debt|round ?off)$",
    re.IGNORECASE,
)


def read_csv(raw: bytes) -> pd.DataFrame:
    """Read everything as text, so nothing is silently converted."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    header = text.split("\n", 1)[0]
    separator = max([",", ";", "\t", "|"], key=header.count)
    return pd.read_csv(io.StringIO(text), sep=separator, dtype=str, keep_default_na=False, quoting=csv.QUOTE_MINIMAL)


def guess_columns(columns) -> dict:
    """Match the file's headers to the names above, ignoring case, spaces and symbols."""
    simple = {re.sub(r"[^a-z]", "", str(c).lower()): c for c in columns}
    return {field: next((simple[a] for a in names if a in simple), None) for field, names in ALIASES.items()}


def to_number(series: pd.Series) -> pd.Series:
    """'₹1,23,456.50' -> 123456.5 and '(500)' -> -500. Unreadable values become blank."""
    text = series.str.strip()
    in_brackets = text.str.match(r"^\(.*\)$")
    text = text.str.replace(r"(?i)rs\.?|inr|[₹£$€,\s()]", "", regex=True)
    numbers = pd.to_numeric(text, errors="coerce")
    return numbers.where(~in_brackets, -numbers)


def day_comes_first(series: pd.Series):
    """Decide 25/12 vs 12/25 from the data. Returns None when the file never settles it."""
    parts = series.str.extract(r"^\s*(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{2,4}").dropna().astype(int)
    if parts.empty:
        return False  # ISO dates or month names: no ambiguity
    first_big, second_big = (parts[0] > 12).any(), (parts[1] > 12).any()
    if first_big and second_big:
        return None  # the file mixes both styles
    return True if first_big else False if second_big else None


def clean(raw: pd.DataFrame, columns: dict, day_first: bool = True):
    """Return (tidy table, cleaning log, warnings)."""
    missing = [f for f in REQUIRED if not columns.get(f)]
    if missing:
        raise ValueError("Pick a column for: " + ", ".join(missing))

    warnings = []
    blank = pd.Series("", index=raw.index)
    df = pd.DataFrame({f: raw[columns[f]].str.strip() if columns.get(f) else blank for f in ALIASES})

    detected = day_comes_first(df["date"])
    if detected is None:
        warnings.append("The dates could be day-first or month-first. Check the date setting in the sidebar.")
    else:
        day_first = detected

    df["date"] = pd.to_datetime(df["date"], dayfirst=day_first, format="mixed", errors="coerce")
    df["quantity"] = to_number(df["quantity"])
    df["unit_price"] = to_number(df["unit_price"])
    df["amount"] = df["quantity"] * df["unit_price"]

    log = [{"step": "Rows in the file", "rows": len(df), "value": df["amount"].sum()}]

    def drop(step, bad):
        nonlocal df
        log.append({"step": step, "rows": -int(bad.sum()), "value": 0.0 - df.loc[bad, "amount"].sum()})
        df = df[~bad]

    # Duplicates are judged on the raw row, so two rows must match in every column.
    drop("Exact duplicate rows", raw.duplicated())
    drop("Unreadable date, quantity or price", df[["date", "quantity", "unit_price"]].isna().any(axis=1))
    drop("Zero or negative price (stock adjustments)", df["unit_price"] <= 0)
    drop("Not a product (postage, fees, discounts)", df["product"].str.match(NON_PRODUCT))
    log.append({"step": "Rows used in the report", "rows": len(df), "value": df["amount"].sum()})

    if df.empty:
        raise ValueError("No usable rows were left after cleaning. Check the column choices.")

    df["product"] = df["product"].str.replace(r"\s+", " ", regex=True)
    df["week_start"] = (df["date"] - pd.to_timedelta(df["date"].dt.weekday, unit="D")).dt.normalize()
    return df.reset_index(drop=True), pd.DataFrame(log), warnings
