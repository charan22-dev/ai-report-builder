"""Ask the real AI for summaries of every sample week and count what the checker blocks.

Costs a few cents. Run: ANTHROPIC_API_KEY=... python eval_ai.py [runs per week]
"""
import os
import sys
from pathlib import Path

from checker import check
from clean import clean, guess_columns, read_csv
from metrics import build, make_facts
from summary import MODEL, write_with_ai

if __name__ == "__main__":
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    raw = read_csv((Path(__file__).parent / "sample_data" / "online_retail_nov_dec_2011.csv").read_bytes())
    sales, _, _ = clean(raw, guess_columns(raw.columns))
    total = blocked = failed = 0
    for week in sorted(sales["week_start"].unique()):
        report = build(sales, week)
        facts = make_facts(report)
        for run in range(runs):
            print(f"\n{week:%d %b %Y}, run {run + 1}")
            try:
                sentences = write_with_ai(facts, "£", os.environ["ANTHROPIC_API_KEY"], report["partial"])
            except Exception as error:
                failed += 1
                print(f"  FAILED: {type(error).__name__}: {str(error)[:200]}")
                continue
            for s in check(sentences, facts):
                total += 1
                blocked += bool(s["problems"])
                print("  BLOCKED" if s["problems"] else "  ok     ", s["text"], s["facts"], "; ".join(s["problems"]))
    print(f"\n{MODEL}: {total} sentences, {blocked} blocked, {failed} failed calls")
