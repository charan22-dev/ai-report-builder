---
name: verify
description: Prove the AI Report Builder works end to end. Use after any change to the app, the numbers, the checker or the export, and before saying a task is done.
---

From the project folder, run:

    uv run --isolated --no-project --python 3.12 --with-requirements requirements.txt --with pytest python .claude/skills/verify/verify.py

It runs the unit tests and the checker evaluation, then opens the real Streamlit app with the sample file and compares two weeks with known numbers. It uses the template summary, so it makes no paid API call.

Then try to break what you changed: a file with odd columns, a week with no earlier week, a sentence worded in a way the tests don't cover. Turn anything that breaks into a test.

Not covered, so check by hand if you touched it: the look of the page, uploading through the browser, the downloaded HTML, and summaries written by the real AI.

Report the last line of the output, what you tried to break, and what you could not check.
