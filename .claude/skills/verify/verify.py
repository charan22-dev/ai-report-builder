"""Prove the app works end to end. Exits 1 if anything is wrong. Never calls the paid API."""
import re
import subprocess
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[3]
failures = []


def expect(name, got, wanted):
    ok = got == wanted
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {got}" + ("" if ok else f" (expected {wanted})"))
    if not ok:
        failures.append(name)


def run(name, *args):
    done = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    print(done.stdout.strip()[-1500:])
    expect(name, "ok" if done.returncode == 0 else done.stderr.strip()[-500:] or "failed", "ok")
    return done.stdout


run("unit tests", "-m", "pytest", "-q", "-p", "no:cacheprovider")
table = run("checker evaluation runs", "eval_checker.py")
rows = re.findall(r"^\| (.+?) \| (\d+) \| (\d+) \|$", table, re.MULTILINE)
expect("checker evaluation: rows read", len(rows), 6)
for name, total, flagged in rows:
    expect(f"checker: {name.lower()}, flagged", int(flagged), 0 if name == "Correct sentence" else int(total))

# Open the real app with the sample file, the way a user would.
app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90)
app.secrets["ANTHROPIC_API_KEY"] = ""  # forces the free template summary
app.run()


def cards():
    return {m.label: m.value for m in app.metric}


def blocked():
    return [e.value for e in app.error]


expect("first screen: crashes", len(app.exception), 0)
expect("first screen: net sales", cards().get("Net sales"), "£306,115")
expect("first screen: orders", cards().get("Orders"), "663")
expect("first screen: blocked sentences", blocked(), [])

week = next(s for s in app.selectbox if s.label == "Week")
week.select_index(0).run()  # newest week: incomplete, contains the 80,995-unit cancelled order
expect("5 Dec week: crashes", len(app.exception), 0)
expect("5 Dec week: average order", cards().get("Average order"), "£950")
expect("5 Dec week: return rate", cards().get("Return rate"), "35.7%")
notes = " ".join(w.value for w in app.warning)
expect("5 Dec week: incomplete warning", bool(re.search("incomplete", notes)), True)
expect("5 Dec week: large-order warning", bool(re.search("Single order lines", notes)), True)

# With a key set, use a stand-in for the AI: it must be called once per new summary and stop at the limit.
import summary

calls = []
real_ai = summary.write_with_ai


def fake_ai(facts, currency, api_key, partial=False):
    calls.append(1)
    return [{"text": "Net sales surged because of the holidays.", "facts": ["net_sales"]},
            *summary.write_with_template(facts, currency, partial)]


summary.write_with_ai = fake_ai
app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90)
app.secrets["ANTHROPIC_API_KEY"] = "not-a-real-key"
app.run()
expect("AI summary: bad sentence is blocked", ["surged" in e for e in blocked()], [True])
app.run()
expect("AI summary: repeat view makes no new call", len(calls), 1)
for symbol in ("$", "€", "₹"):
    for i in (0, 2):
        next(s for s in app.selectbox if s.label == "Currency").set_value(symbol)
        next(s for s in app.selectbox if s.label == "Week").select_index(i).run()
expect("AI summary: calls stop at the visitor limit", len(calls), 5)
expect("AI summary: visitor is told", any("used its AI summaries" in i.value for i in app.info), True)
expect("AI summary: report still works", [len(app.exception), blocked()], [0, []])
summary.write_with_ai = real_ai

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'VERIFIED: all checks passed'}")
sys.exit(bool(failures))
