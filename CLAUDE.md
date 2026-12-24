# AI Report Builder

Messy sales CSV in, checked weekly report out. Read README.md for how it works, docs/PRODUCT.md for what it must never do, docs/SECURITY.md for the threat model.

- Charan must be able to explain every line in an interview. Prefer plain, short code over clever code, and explain what changed and why in a few sentences.
- SQL calculates every number, AI only words the summary, and plain Python checks it. Keep those three jobs in separate files.
- Run the `verify` skill after any change to what the app does. Don't say something works until it prints VERIFIED.
- If a change alters an expected number in verify.py, explain why before editing the expectation. Never loosen a check to make it pass.
- Fixing a bug starts with a test that fails because of it.
- README claims must match what was actually tested.
- Ask before pushing, deploying, or making a paid API call.
