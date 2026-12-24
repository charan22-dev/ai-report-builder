"""Step 4: check every sentence against the facts it cites. No AI is used here.

Wording is checked with an allowlist: a sentence may only use words we know are safe.
A list of banned words can't work, because there is always another way to say "surged" or "because".
"""
import re

NUMBER = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?(?:\s?(?:%|k\b|m\b|million\b|lakh\b|crore\b))?", re.IGNORECASE)
SCALE = {"k": 1e3, "m": 1e6, "million": 1e6, "lakh": 1e5, "crore": 1e7}
CHANGE_UNITS = ("change", "points", "money_change")

UP = set("up rose risen grew grown increase increased higher gained climbed".split())
DOWN = set("down fell fallen decrease decreased decline declined drop dropped lower".split())
PLAIN = set("""a an and at average best biggest but check checking compared customers for gross has have in incomplete is it its
known largest last net next of order orders points previous product rate region return returns sales seller share
sold than the there this to top total value was week were with worth""".split())
ALLOWED = UP | DOWN | PLAIN
# "on", "by" and "so" can introduce a cause ("down on returns"), so they are only allowed in these forms.
SAFE_PHRASES = re.compile(r"\bon (?:the previous|last) week\b|\bso far\b|\bby (?=\W?\d)", re.IGNORECASE)

# A metric may only be named if a fact about it is cited. Product and region facts are all net sales.
METRICS = {
    r"\bnet sales\b": ("net_sales", "product_", "biggest_", "top_region"),
    r"\borders\b": ("orders",),
    r"\baverage order\b": ("avg_order",),
    r"\bcustomers\b": ("customers",),
    r"\breturns?\b": ("return_rate",),
}


def matches(token: str, fact: dict) -> bool:
    """True if the number equals the fact at the precision it was written."""
    digits = re.match(r"[-+]?[\d,]*\.?\d*", token).group().rstrip(".")
    suffix = token[len(digits):].strip().lower()
    if (suffix == "%") != (fact["unit"] in ("percent", "change")):
        return False
    if digits[0] in "+-" and (digits[0] == "+") != (fact["value"] > 0):
        return False
    scale = SCALE.get(suffix, 1)
    decimals = len(digits.split(".")[1]) if "." in digits else 0
    written = abs(float(digits.replace(",", "")))
    # Half a unit in the last written digit, plus a hair for floating point.
    return abs(written - abs(fact["value"]) / scale) <= 0.5 * 10 ** -decimals + 1e-9


def check_sentence(sentence: dict, facts: dict) -> list:
    """Return a list of problems. An empty list means the sentence passed."""
    unknown = [key for key in sentence["facts"] if key not in facts]
    if unknown:
        return [f"cites a fact that does not exist: {', '.join(unknown)}"]
    cited = [facts[key] for key in sentence["facts"]]
    if not cited:
        return ["cites no facts"]

    problems = []
    text = sentence["text"]
    # Names like "SET OF 3 CAKE TINS" contain digits, so take names out before looking for numbers.
    for name in sorted({f["name"] for f in facts.values() if "name" in f}, key=len, reverse=True):
        if name in text and not any(f.get("name") == name for f in cited):
            problems.append(f"names {name} without citing it")
        if name not in text and any(f.get("name") == name for f in cited):
            problems.append(f"doesn't say it is about {name}")
        text = text.replace(name, " ")

    for token in NUMBER.findall(text):
        if not any(matches(token, fact) for fact in cited):
            problems.append(f"{token.strip()} does not match the data")

    words = re.findall(r"[^\W\d_]+", NUMBER.sub(" ", SAFE_PHRASES.sub(" ", text)).lower())
    unsafe = [w for w in words if w not in ALLOWED]
    if unsafe:
        problems.append(f"uses words that cannot be checked: {', '.join(unsafe)}")

    for pattern, prefixes in METRICS.items():
        if re.search(pattern, text, re.IGNORECASE) and not any(key.startswith(prefixes) for key in sentence["facts"]):
            problems.append(f"mentions {pattern[2:-2].replace('?', '')} without citing it")

    # One change per sentence, so there is never doubt about which number a direction belongs to.
    changes = [f["value"] for f in cited if f["unit"] in CHANGE_UNITS]
    says_up, says_down = bool(UP & set(words)), bool(DOWN & set(words))
    if len(changes) > 1:
        problems.append("describes more than one change")
    elif not changes and (says_up or says_down):
        problems.append("claims a change without citing one")
    elif changes and (says_up, says_down) != (changes[0] > 0, changes[0] < 0):
        problems.append("gets the direction of the change wrong, or doesn't state it")
    return problems


def check(sentences: list, facts: dict) -> list:
    return [{**s, "problems": check_sentence(s, facts)} for s in sentences]
