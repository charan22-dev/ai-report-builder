"""Break correct sentences on purpose and count how many the checker catches.

Run: python eval_checker.py
"""
import re
from pathlib import Path

from checker import NUMBER, check_sentence
from clean import clean, guess_columns, read_csv
from metrics import build, make_facts, show
from summary import write_with_template

FLIP = {"up": "down", "down": "up", "fell": "rose"}


def cases():
    raw = read_csv((Path(__file__).parent / "sample_data" / "online_retail_nov_dec_2011.csv").read_bytes())
    sales, _, _ = clean(raw, guess_columns(raw.columns))
    for week in sorted(sales["week_start"].unique())[1:]:
        facts = make_facts(build(sales, week))
        for good in write_with_template(facts, "£"):
            yield "Correct sentence", good, facts
            names = [f["name"] for f in facts.values() if "name" in f]
            masked = good["text"]
            for name in names:
                masked = masked.replace(name, "\0" * len(name))
            for m in NUMBER.finditer(masked):
                token = m.group()
                swap = lambda new: {**good, "text": good["text"][:m.start()] + new + good["text"][m.end():]}
                value = float(re.sub(r"[^\d.]", "", token))
                tail = "%" if "%" in token else ""
                style = ",.1f" if "." in token else ",.0f"
                yield "Number off by 5%", swap(f"{value * 1.05 + (0.1 if tail else 1):{style}}{tail}"), facts
                yield "First digit changed", swap(token.replace(token[0], str(int(token[0]) % 9 + 1), 1)), facts
                other = next((f for k, f in facts.items() if k not in good["facts"] and (f["unit"] in ("percent", "change")) == bool(tail)
                              and abs(f["value"]) != value), None)
                if other:
                    yield "Real number, wrong metric", swap(show(other["value"], other["unit"], "")), facts
            for word, opposite in FLIP.items():
                if re.search(rf"\b{word}\b", good["text"]):
                    yield "Wrong direction", {**good, "text": re.sub(rf"\b{word}\b", opposite, good["text"], count=1)}, facts
            yield "Invented cause", {**good, "text": good["text"][:-1] + " because of the holidays."}, facts


if __name__ == "__main__":
    counts = {}
    for kind, sentence, facts in cases():
        flagged = bool(check_sentence(sentence, facts))
        total, hit = counts.get(kind, (0, 0))
        counts[kind] = (total + 1, hit + flagged)
        if flagged == (kind == "Correct sentence"):
            print("MISSED" if kind != "Correct sentence" else "FALSE ALARM", "|", kind, "|", sentence["text"])
    print("\n| Test | Sentences | Flagged |\n|---|---|---|")
    for kind, (total, hit) in counts.items():
        print(f"| {kind} | {total} | {hit} |")
