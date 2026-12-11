# AI slop version (kept for comparison only, never deployed)

This folder keeps the **unreviewed** first version that an AI assistant (Claude) generated from one short prompt, accepted exactly as it came out:

> Make a typing speed test website in Flask with a page that shows WPM and accuracy.

Nothing in this folder was reviewed, fixed or tested. It exists only so the group can show the difference between AI output accepted as-is ("AI slop") and the engineered system in the main project (section 9 of the ELEC4 requirements).

| File | What it is |
|---|---|
| `app.py` | The slop Flask app: one file, hard-coded secret key, results kept in a Python list, trusts whatever WPM the browser sends. |
| `templates/index.html` | The slop main screen: purple gradient, fake "10,000+ users" stats, buttons that go nowhere, fixed widths that break on phones. |
| `scoring.py` | The slop version of the scoring feature (WPM and accuracy). |

**Do not deploy this folder.** It is not imported by the real app.

## Proof with tests

Run the same scoring tests against both versions:

```
python -m scripts.compare_slop
```

The script writes `docs/slop-test-results.txt` and `docs/slop-comparison.json`, which the Compare page (`/compare`) shows.
