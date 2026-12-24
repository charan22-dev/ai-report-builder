# Threat model

DRAFT: Charan to confirm the "Accepted" section. Claude will follow it literally.

**What it is:** a portfolio demo, meant to be public, with no login and no database.

**Protect**
- The Anthropic API key. It lives in `.streamlit/secrets.toml` or an environment variable, never in code or git.
- API spend. The app allows 5 new AI summaries per visitor and 100 a day, then uses the template. A restart resets the count, so also keep a spend limit on the key.
- Uploaded sales files. They are cached in memory, not written to disk by this code. Only totals, product names and region names go to Anthropic, never rows or customer names.

**Likely problems**
- Text inside a CSV that tries to instruct the AI or inject HTML. Names are treated as data in the prompt and escaped in the export. Keep both.
- A very large upload that slows the app.

**Accepted**
- Anyone with the link can use the app.
- No accounts or audit log while it is a demo.
