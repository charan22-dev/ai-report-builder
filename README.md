# AI Report Builder

![AI Report Builder: the return rate jumped to 35.7% because of one cancelled order for 80,995 paper birds](images/cover.png)

Turns a messy sales CSV into a weekly report. SQL calculates every number, AI writes the summary, and a checker compares each sentence with the data before it reaches the report.

[**Live app**](https://ai-report-builder-charan.streamlit.app)

*The app sleeps when nobody has used it for a while. If you see a "wake up" button, click it and give it a minute.*

## Why the checker matters

AI summaries can state a wrong number with full confidence. Here the AI never sees the sales rows and never does maths. It gets a short list of calculated facts and must cite the ones it uses. Plain Python then blocks any sentence with a number that doesn't match its cited fact, a wrong direction (up or down), a metric it didn't cite, or any word outside a short approved list.

The approved list is what stops invented causes. My first version had a list of banned words ("because", "due to"), and "sales surged" or "reflecting weak demand" got past it. There is always another way to word a cause, so the checker now allows only words known to be safe. The cost is that it can block a correct sentence that uses an unusual word.

To test the checker, `eval_checker.py` breaks correct sentences on purpose:

| Test | Sentences | Flagged |
|---|---|---|
| Correct sentence | 15 | 0 |
| Number off by 5% | 24 | 24 |
| First digit changed | 24 | 24 |
| Real number, wrong metric | 24 | 24 |
| Wrong direction | 12 | 12 |
| Invented cause | 15 | 15 |

These are template sentences with planted errors, not a sample of real AI mistakes. `tests/test_report.py` adds 17 differently worded errors that the first version missed. The new checker blocks all of them.

## How the real AI did

Claude Haiku 5.5 wrote summaries for all four sample weeks in the live app, and every sentence was checked by reading it, with Claude Code's help (24 Dec 2026).

| Round | Summaries | Sentences | Passed | Blocked |
|---|---|---|---|---|
| While tuning the checker | 11 | 66 | 63 | 3 |
| Final version | 4 | 24 | 24 | 0 |

- **No wrong numbers or directions** in any of the 90 sentences, so this run did not show the checker catching a real AI mistake. The planted errors above test that.
- **All three blocks were false alarms:** good sentences stopped for "but", "checking" and "value". Those words are now allowed.
- **Reading the sentences that passed found two gaps:** one never said which region it meant, and "so" could introduce a cause. Both are now blocked, with tests.
- The whole test cost about 2 US cents.

## What it found in the sample data

In the last week of the data, one customer order for 80,995 paper birds (£168,470) was placed and then cancelled 12 minutes later. Net sales are unaffected, but it doubles the average order value to £950 and pushes returns to 35.7% of gross sales. The app flags the two lines so nobody reports that as a real change.

## How it works

1. `clean.py` matches column names, reads dates and currency, removes bad rows and logs what each step was worth.
2. `metrics.py` calculates the numbers with SQL (DuckDB) and builds the list of facts.
3. `summary.py` asks Claude for the summary. Without an API key it uses a template.
4. `checker.py` checks every sentence.
5. `export.py` writes the report as one HTML file.

`app.py` is the Streamlit screen that connects them.

## Definitions

- **Net sales:** sales minus returns. Postage, fees, discounts and manual adjustments are excluded.
- **Average order value:** gross sales divided by the number of sales orders.
- **Return rate:** value of returns in the week divided by gross sales in the week. A return may belong to an earlier week's order.
- **Duplicates:** rows identical in every column are treated as double entries and removed. If your system records two identical lines on purpose, that would undercount sales.

## Run it

```
pip install -r requirements.txt
streamlit run app.py
```

For AI summaries, set `ANTHROPIC_API_KEY`, or add it to `.streamlit/secrets.toml`. Never commit the key.

Tests: `pip install pytest`, then `python -m pytest`. One test recalculates net sales and orders for all four weeks in plain Python and compares them with the SQL.

## Limits

- The checker can't judge whether a sentence is useful. If one sentence cites several facts, it could still attach a number to the wrong one of them.
- The real-AI test is small: 90 sentences from one dataset. Other data could bring out words the checker wrongly blocks. `eval_ai.py` repeats the test.
- With an API key set, the app allows 5 new AI summaries per visitor and 100 a day, then uses the template.
- One currency per file. Weeks run Monday to Sunday.
- With an API key set, product and region names and weekly totals are sent to Anthropic. Sales rows and customer names are not.

## Data

77,684 real rows (14 Nov to 9 Dec 2011) from [Online Retail](https://doi.org/10.24432/C5BW33), Daqing Chen, UCI Machine Learning Repository, CC BY 4.0. Shortened by date, otherwise unchanged.

---
Built by [Charan Narayan](https://github.com/charan22-dev). See also: [Complaint Radar](https://github.com/charan22-dev/complaint-radar), AI triage for credit-card complaints, and [Checkout Leak Finder](https://github.com/charan22-dev/checkout-leak), funnel analysis on 4.3 million GA4 events.
