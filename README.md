# TypeTrack: Typing Speed and Accuracy Trainer (CS-27)

[![Tests](https://github.com/YOUR-ACCOUNT/typing-speed-trainer/actions/workflows/tests.yml/badge.svg)](https://github.com/YOUR-ACCOUNT/typing-speed-trainer/actions/workflows/tests.yml)

> A Flask web app that measures students' typing speed and accuracy, shows which keys they miss, and lets instructors follow their class.

TypeTrack is a Python Flask web app for typing practice. Students practice with texts sorted by level, take timed tests, race classmates or an AI opponent, and see their words per minute (WPM), accuracy and most-missed keys. Instructors manage the practice texts, follow each student's progress and the class leaderboard, and import new passages through a five-stage processing pipeline.

**Live URL:** https://typetrack.onrender.com _(replace with your Render URL after deploying; set `TYPETRACK_PUBLIC_URL` to the same value)_
**Repository:** https://github.com/YOUR-ACCOUNT/typing-speed-trainer _(replace with your GitHub link)_
**Architecture page:** `/architecture` on the live site, or open [`docs/architecture.html`](docs/architecture.html)

**Contents:**
[2. Problem](#2-problem-objectives-and-users) ·
[3. Features](#3-features) ·
[4. Tech stack](#4-tech-stack) ·
[5. Architecture](#5-system-architecture) ·
[6. Pipeline](#6-processing-pipeline) ·
[7. Course topics](#7-course-topics-map) ·
[8. REST API](#8-rest-api) ·
[9. External APIs](#9-external-apis) ·
[10. Install and run](#10-install-and-run) ·
[11. Environment variables](#11-environment-variables) ·
[12. Database and sample data](#12-database-setup-and-sample-data) ·
[13. Testing](#13-testing) ·
[14. Deployment](#14-deployment) ·
[15. AI slop vs engineered](#15-ai-slop-vs-engineered) ·
[16. AI usage](#16-ai-usage-disclosure) ·
[17. Contributors](#17-contributors)

---

## 2. Problem, objectives and users

**Problem.** Students in computer classes type slowly and make the same mistakes again and again, but nobody measures it. Teachers have no simple way to see who is improving, which keys a class keeps missing, or to give practice material at the right level. Free typing sites track one person at a time and do not belong to a class.

**Objectives**

1. Measure typing speed (WPM) and accuracy on the server, the same way for every student.
2. Record every mistake as an expected key and a typed key, so students and teachers can see which keys need work.
3. Give practice texts at three levels and timed tests of 30, 60 or 120 seconds.
4. Show progress over time with charts, and a fair class leaderboard.
5. Let instructors manage their class and add new practice texts safely through a validated pipeline.
6. Make practice fun with races against classmates (party code) or an AI opponent (Easy, Normal, Hard).

**Users**

| Role | What they do |
|---|---|
| Student | Joins a class with the class code; practices; takes timed tests; races; reads their history, charts and the leaderboard; looks up words they mistyped. |
| Instructor | Creates a class code; follows each student; resets passwords; removes students; exports results as CSV; adds, edits and deletes practice texts; runs the pipeline. |
| Guest | Sees the home page, the Architecture page and the AI slop comparison; creates an account. |

---

## 3. Features

| Feature | Where | Screenshot |
|---|---|---|
| Practice texts by level (beginner, intermediate, advanced) | **Practice** | [practice.png](docs/screenshots/practice.png) |
| Timed typing tests (30, 60 or 120 s) with live WPM, accuracy, errors and timer | **Timed Test** | [compare-after-desktop.png](docs/screenshots/compare-after-desktop.png) |
| WPM and accuracy computed on the server; character-by-character review | Result page | [result.png](docs/screenshots/result.png) |
| Error analysis by character (expected key, typed key, count) | Result, Dashboard, History | [result.png](docs/screenshots/result.png) |
| Look up mistyped words (Free Dictionary API) | Result page | [result.png](docs/screenshots/result.png) |
| Progress history with Matplotlib charts | **History**, **Dashboard** | [history.png](docs/screenshots/history.png), [dashboard.png](docs/screenshots/dashboard.png) |
| Class leaderboard (filters by level and period) | **Leaderboard** | [leaderboard.png](docs/screenshots/leaderboard.png) |
| Races with a party code or invite link, or against an AI (Easy, Normal, Hard) | **Race** | [race.png](docs/screenshots/race.png) |
| Class overview, student detail, password reset, remove student, CSV export | Instructor **My Class** | [instructor-class.png](docs/screenshots/instructor-class.png) |
| Add, edit, delete practice texts | Instructor **Practice Texts** | |
| Five-stage pipeline: CSV upload, sample data, ZenQuotes import, dry run, run log | **Pipeline** | [pipeline.png](docs/screenshots/pipeline.png) |
| System architecture page (light and dark mode, responsive) | `/architecture` | [architecture.png](docs/screenshots/architecture.png), [dark](docs/screenshots/architecture-dark.png), [phone](docs/screenshots/architecture-phone.png) |
| AI slop vs engineered comparison | `/compare` | [compare page](#15-ai-slop-vs-engineered) |
| REST API with JSON errors | `/api/...` | [section 8](#8-rest-api) |
| Show/Hide password, phone menu, stacked tables, phone-sized charts | Every page | [compare-after-phone.png](docs/screenshots/compare-after-phone.png) |

![Home page](docs/screenshots/home.png)
![Result page with error analysis and word lookup](docs/screenshots/result.png)
![Pipeline page](docs/screenshots/pipeline.png)

**How scores are calculated**

- A "word" is 5 characters, including spaces and punctuation.
- **WPM** = correct characters ÷ 5 ÷ minutes. **Raw WPM** = all typed characters ÷ 5 ÷ minutes.
- **Accuracy** = correct characters ÷ typed characters × 100.
- Fair play: one-time session token per attempt, the server's own clock caps the time, results over 250 raw WPM are rejected, pasting is blocked, tests under 50 characters never reach the leaderboard.

---

## 4. Tech stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ (tested on 3.11, 3.12 and 3.13) |
| Web framework | Flask 3 (blueprints, Jinja2 templates), Flask-WTF for CSRF tokens |
| Database | SQLite through Python's built-in `sqlite3` |
| Charts | Matplotlib (PNG images, normal and phone sizes) |
| External APIs | `requests` (Free Dictionary API, ZenQuotes API) |
| Configuration | `python-dotenv` reads `.env` |
| Frontend | HTML, CSS and plain JavaScript; Mermaid.js (bundled in `trainer/static/vendor/`) for diagrams |
| Tests | Built-in `unittest` and `unittest.mock` |
| Production server | waitress on Render |
| CI | GitHub Actions |

**Installed modules** (`pip list` inside the virtual environment; `requirements.txt` is the output of `pip freeze`):

| Module | Version | Why |
|---|---|---|
| Flask | 3.1.3 | Web framework |
| Werkzeug | 3.1.9 | Flask's request handling and password hashing |
| Jinja2 | 3.1.6 | HTML templates |
| MarkupSafe | 3.0.4 | Safe HTML escaping for Jinja2 |
| itsdangerous | 2.2.0 | Signs the session cookie |
| click | 8.5.1 | `flask` command line |
| blinker | 1.9.0 | Flask signals |
| Flask-WTF | 1.3.0 | CSRF protection |
| WTForms | 3.3.2 | Needed by Flask-WTF |
| matplotlib | 3.11.2 | Progress and error charts |
| numpy, pillow, contourpy, cycler, fonttools, kiwisolver, pyparsing, python-dateutil, packaging | see `requirements.txt` | Needed by matplotlib |
| requests | 2.34.2 | Calls the external APIs |
| certifi, charset-normalizer, idna, urllib3 | see `requirements.txt` | Needed by requests |
| python-dotenv | 1.2.4 | Loads `.env` |
| waitress | 3.0.2 | Production web server |
| tzdata | 2026.6 | Time zone data |
| colorama | 0.4.6 | Windows only, needed by click |

---

## 5. System architecture

The full, interactive diagram is the **Architecture** page (`/architecture`, also saved as [`docs/architecture.html`](docs/architecture.html)). It has a status legend (Live / Inactive / Simulated / Planned), the six layers with the connections between them, the build and deploy pipeline, the processing pipeline, three runtime flows, the data model, and a list of what is not built yet. It is responsive and has light and dark modes.

![Architecture page](docs/screenshots/architecture.png)

```mermaid
flowchart TB
  subgraph L1["1. Users"]
    S[Student]
    I[Instructor]
    G[Guest]
  end
  subgraph L2["2. Hosting"]
    R["Render web service<br/>waitress app:app"]
    GH["GitHub + GitHub Actions"]
  end
  subgraph L3["3. Frontend"]
    T["Jinja2 pages + CSS"]
    JS["typing.js · race.js · dictionary.js"]
  end
  subgraph L4["4. Backend (Flask)"]
    BP["Blueprints: auth, main, stats,<br/>instructor, race, pages"]
    API["REST API /api"]
    P["pipeline/ (5 stages)"]
    SV["services/ (API clients)"]
  end
  subgraph L5["5. Data"]
    DB[("SQLite: users, texts, results,<br/>char_errors, races, race_players,<br/>pipeline_runs/_stages/_rejects")]
    F["data/raw, data/processed"]
  end
  subgraph L6["6. External APIs"]
    D["Free Dictionary API"]
    Z["ZenQuotes API"]
  end
  L1 -->|HTTPS| R
  GH -->|deploy on push| R
  R --> T
  T -->|forms + CSRF, fetch JSON| BP
  JS -->|fetch JSON| API
  BP --> DB
  API --> DB
  API --> P
  P --> DB
  P --> F
  API --> SV
  P --> SV
  SV -->|requests, 5 s timeout, cache| D
  SV --> Z
```

| Status | Meaning | Examples |
|---|---|---|
| Live | Built and running | Every page, the REST API, the pipeline, both external APIs |
| Inactive | Set up, not switched on | Render persistent disk (the free plan has none) |
| Simulated | Imitates something real | AI race opponents |
| Planned | Not built yet | WebSocket races, hosted PostgreSQL, email notices |

---

## 6. Processing pipeline

Practice passages go through five stages before students can type them. Each stage is its own class in `pipeline/` that overrides `PipelineStage.run()`. `pipeline/run.py` runs them in order and logs records in, records out, rejected rows and run time. The logs go to the database (`pipeline_runs`, `pipeline_stages`, `pipeline_rejects`) and to `data/processed/` (`pipeline.log`, `last_run.json`, `rejects.csv`). The **Pipeline** page shows the last run of each stage with its status, records in and out, and run time.

```mermaid
flowchart LR
  A["1. Acquire<br/>CSV upload, JSON, ZenQuotes API"] --> B["2. Validate<br/>5 rule classes"]
  B -->|valid| C["3. Clean<br/>fix quotes, drop duplicates"]
  B -->|invalid| X["Rejected rows<br/>pipeline_rejects, rejects.csv"]
  C -->|duplicate| X
  C --> D["4. Process<br/>difficulty score, level"]
  D --> E[("5. Store<br/>SQLite texts")]
  E --> F["REST API<br/>/api/texts, /api/pipeline/runs"]
  F --> G["Pages<br/>Practice, Pipeline, charts"]
```

| # | Stage | File | What it does | Input | Output |
|---|---|---|---|---|---|
| 1 | Acquire | `pipeline/acquire.py`, `pipeline/sources.py` | Reads rows from an uploaded CSV, a JSON file or the ZenQuotes API. | CSV/JSON file or API response | List of raw row dictionaries |
| 2 | Validate | `pipeline/validate.py` | Checks required fields, title and text length, level and keyboard-typeable characters. | Raw rows | Passage objects; bad rows rejected with a reason |
| 3 | Clean | `pipeline/clean.py` | Fixes curly quotes and spacing, removes exact duplicates (set) and near duplicates (recursive edit distance). | Passage objects | Unique, tidy passages |
| 4 | Process | `pipeline/process.py` | Scores difficulty from word length, symbols, capitals and length, and fills in a missing level. | Unique passages | Passages with difficulty and level |
| 5 | Store | `pipeline/store.py` | Saves the passages to the texts table and logs the run, its stages and every rejected row. | Scored passages | New practice texts and a pipeline run log |

**Run it**

```
python -m pipeline.run                     # data/raw/passages.csv (28 rows, 6 bad on purpose)
python -m pipeline.run --source json       # data/raw/passages.json
python -m pipeline.run --source quotes     # ZenQuotes API
python -m pipeline.run --dry-run           # run every stage but save nothing
```

Sample output of the first run on an empty database: 28 rows in; Validate rejects 4 (missing title, text too short, level "expert", an emoji); Clean rejects 2 (an exact duplicate and a 96%-similar copy); 22 passages are stored. Running it again rejects every row as a duplicate. More detail: [`docs/pipeline.md`](docs/pipeline.md).

---

## 7. Course topics map

| Topic | File → function / class | What it shows |
|---|---|---|
| Comments | `pipeline/clean.py` → `word_edit_distance`; `models/passage.py` → `Passage.compute_difficulty`; every module in `pipeline/`, `services/`, `models/` | Module, class and function docstrings, plus `#` comments where the reason is not obvious (`app.py`, `scripts/seed.py`) |
| `input()` | `scripts/seed.py` → `main` | Asks "Delete everything and reseed? [y/N]" before replacing existing data; handles `EOFError` |
| Arithmetic operators `+ - * /` | `trainer/typing_logic.py` → `words_per_minute`, `accuracy_percent`; `models/passage.py` → `Passage.compute_difficulty` | WPM = chars / 5 / minutes; difficulty formula |
| `//` and `%` | `trainer/typing_logic.py` → `format_duration` | `75` seconds → `1:15` (minutes `//`, seconds `%`), used as the `clock` filter on History |
| `**` | `models/passage.py` → `Passage.compute_difficulty` | `word_count() ** 0.5` (square root) |
| Strings | `pipeline/clean.py` → `normalize_text`, `normalize_title`; `trainer/typing_logic.py` → `key_name`, `collapse_whitespace`; f-strings in `pipeline/run.py` → `format_report` | Replace, split/join, slicing, upper case, formatting |
| Selection (`if`/`elif`/`else`) | `models/passage.py` → `Passage.suggested_level`; `pipeline/run.py` → `make_source` | Picks beginner / intermediate / advanced from the score |
| `while` loop | `trainer/main.py` → `_pick_texts_for_duration`; `trainer/race_engine.py` → `_new_code` | Adds texts until a timed test is long enough; retries until a party code is unused |
| `for` loop, `break`, `continue` | `trainer/typing_logic.py` → `mistyped_words`; `pipeline/validate.py` → `ValidateStage.run`; `pipeline/run.py` → `run_pipeline` | `continue` skips correct words and rejected rows; `break` stops at the limit or the end of the typed text |
| Lists | `pipeline/sources.py` → `CsvSource.read`; `pipeline/clean.py` → `CleanStage.run` | Building lists of rows and passages |
| Tuples | `models/passage.py` → `LEVELS`, `Passage.word_tuple`; `pipeline/run.py` → `STAGE_NAMES`; `pipeline/validate.py` → `DEFAULT_RULES` | Fixed, hashable data |
| Dictionaries | `models/passage.py` → `Passage.to_record`; `pipeline/validate.py` → `FIXABLE_CHARACTERS`; `trainer/api.py` → `text_json`, `result_json` | Records, lookup tables, JSON responses |
| Sets | `pipeline/clean.py` → `CleanStage.run` (`seen_fingerprints`); `services/dictionary.py` → `DictionaryService._not_found`; `trainer/typing_logic.py` → `mistyped_words` (`seen`) | Fast duplicate checks |
| Functions | `trainer/typing_logic.py` (`evaluate`, `compare_texts`, `build_diff`); `pipeline/clean.py` → `similarity` | Parameters, defaults, return values |
| Modules and packages | `pipeline/`, `services/`, `models/`, `scripts/`, `trainer/` | `import`, `from … import`, `python -m pipeline.run`, `python -m scripts.seed` |
| Custom exceptions | `pipeline/errors.py` (`PipelineError`, `AcquireError`, `ValidationError`, `DuplicatePassageError`, `StoreError`); `services/errors.py` (`ServiceError`, `ServiceUnavailableError`, `WordNotFoundError`, `InvalidWordError`); `trainer/race_engine.py` → `RaceError` | Exception classes with extra fields (`field`, `row_number`, `similarity`, `status_code`) |
| `try` / `except` / `else` / `finally` | `pipeline/run.py` → `run_pipeline` (all four); `pipeline/validate.py` → `ValidateStage.run` (`try`/`except`/`else`); `pipeline/base.py` → `PipelineStage.execute` (`finally` times the stage); `pipeline/sources.py` → `CsvSource.read` (`finally` closes the file) | Errors become rejected rows or a failed stage instead of a crash |
| File input/output | `pipeline/sources.py` → `CsvSource.read`, `JsonSource.read`; `pipeline/run.py` → `write_outputs`; `models/pipeline_report.py` → `PipelineReport.write_json`; `trainer/instructor.py` → `export_csv` | Reads CSV/JSON, writes JSON, CSV and a log file |
| Recursion (justified) | `pipeline/clean.py` → `word_edit_distance` | Edit distance between two word lists is defined by the distance of shorter lists, so recursion matches the definition. The base case is an empty list, and `functools.lru_cache` stops the same sub-problem from being solved twice (from exponential to len(a) × len(b) calls). It powers near-duplicate detection. |
| Classes and constructors | `models/passage.py` → `Passage.__init__`; `services/http_client.py` → `CachedJsonClient.__init__` | Objects with state and methods |
| Protected and private attributes | `Passage._difficulty` (protected), `Passage.__content` (private, changed only through `replace_content`); `CachedJsonClient.__cache`, `__lock` (private) | Encapsulation; tests check the name mangling |
| Inheritance | `pipeline/base.py` → `PipelineStage` → `AcquireStage`, `ValidateStage`, `CleanStage`, `ProcessStage`, `StoreStage`; `pipeline/sources.py` → `PassageSource` → `CsvSource`, `JsonSource`, `ZenQuotesSource`; `services/http_client.py` → `CachedJsonClient` → `DictionaryService`, `ZenQuotesService` | Subclasses reuse `execute()`, `get_json()` and the cache |
| Polymorphism (overriding) | `run()` in every stage; `check()` in every `Rule` subclass (`pipeline/validate.py`); `read()`/`describe()` in every source; `parse()` and `handle_status()` (with `super()`) in the services | The runner calls the same method on different objects |
| Git and GitHub | `.gitignore`, `.github/workflows/tests.yml`, commit history, pull requests | Feature branches, reviews, CI on every push |

---

## 8. REST API

Every endpoint is under `/api` and uses JSON. A `POST`, `PUT` or `PATCH` without a JSON body gets `415`. Every error has the same shape: `{"error": "message"}`. The API uses the same login session as the website (log in with `POST /api/session`). It is exempt from CSRF tokens because it only accepts JSON bodies, which browsers cannot send cross-site without CORS.

**Status codes:**

| Code | Meaning |
|---|---|
| 200 | OK |
| 201 | Created |
| 204 | Deleted, no content |
| 400 | Invalid input |
| 401 | Not logged in |
| 403 | Wrong role or not the owner |
| 404 | Not found |
| 405 | Method not allowed |
| 409 | Conflict (duplicate title, race already started or full) |
| 415 | Not JSON |
| 429 | Too many logins |
| 500 | Server error (no details leaked) |
| 503 | External API unavailable |

| Method | Path | Description | Request body | Sample response | Role |
|---|---|---|---|---|---|
| POST | `/api/session` | Log in | `{"username": "alice", "password": "student123"}` | `200 {"user": {"id": 21, "username": "alice", "full_name": "Alice Tan", "role": "student", "class_code": "CS101"}}` | Anyone |
| DELETE | `/api/session` | Log out | – | `204` | Anyone |
| GET | `/api/me` | Current user | – | `200 {"user": {...}}` | Logged in |
| GET | `/api/texts?level=beginner` | List practice texts | – | `200 {"count": 13, "texts": [{"id": 3, "title": "At the Library", "level": "beginner", "difficulty": 27.7, "source": "built-in", ...}]}` | Logged in |
| GET | `/api/texts/<id>` | One text | – | `200 {"id": 1, "title": "...", "content": "...", "can_edit": false}` | Logged in |
| POST | `/api/texts` | Create a text (validated; difficulty computed) | `{"title": "API Drill", "level": "beginner", "content": "at least 20 typeable characters"}` | `201 {"id": 38, "source": "instructor", "difficulty": 23.1, ...}`; `400`, `409` duplicate title | Instructor |
| PUT | `/api/texts/<id>` | Replace a text | same as POST | `200 {...}`; `403` not the owner | Instructor (owner) |
| DELETE | `/api/texts/<id>` | Delete a text | – | `204`; `403`, `404` | Instructor (owner) |
| GET | `/api/results?mode=test&limit=20&offset=0&student_id=` | Typing results (instructors may pass `student_id`) | – | `200 {"results": [{"id": 12, "wpm": 41.5, "accuracy": 91.3, "mode": "practice", ...}], "total": 12, "limit": 20, "offset": 0}` | Student (own) / Instructor (class) |
| GET | `/api/results/<id>` | One result with its character errors | – | `200 {"id": 12, "wpm": 41.5, "char_errors": [{"expected": "e", "typed": "r", "count": 5}]}` | Owner or their instructor |
| GET | `/api/stats/summary` | Totals and averages | – | `200 {"tests_taken": 8, "best_wpm": 43.5, "avg_wpm": 36.8, "avg_accuracy": 87.8, ...}` | Student / Instructor |
| GET | `/api/stats/errors?limit=10` | Most-missed keys | – | `200 {"errors": [{"char": "e", "typed_as": "r", "total": 132, "share": 32.3}]}` | Student / Instructor |
| GET | `/api/leaderboard?level=&period=all\|30\|7` | Class leaderboard | – | `200 {"class_code": "CS101", "leaderboard": [{"rank": 1, "full_name": "Bryan Morales", "best_wpm": 68.8, ...}]}` | Logged in |
| POST | `/api/races` | Create a room or AI race | `{"kind": "room", "level": "beginner"}` or `{"kind": "ai", "level": "beginner", "difficulty": "hard"}` | `201 {"code": "3VXMEB", "status": "waiting", "players": [...], ...}` | Logged in |
| GET | `/api/races/<code>` | Race state (polled by `race.js`) | – | `200 {"status": "running", "players": [...], "me": {...}}`; `403` not a player | Player |
| POST | `/api/races/<code>/players` | Join with a party code | `{}` | `201` joined, `200` already in; `404` unknown code; `409` started or full | Logged in |
| PUT | `/api/races/<code>/players/me` | Send typing progress | `{"typed": "Our small gar", "mistakes": 1}` | `200 {state}`; `400 {"error": "...unrealistic...", "state": {...}}` | Player |
| DELETE | `/api/races/<code>/players/me` | Leave before the start | – | `204`; `409` already started | Player |
| POST | `/api/races/<code>/start` | Start the countdown | `{}` | `200 {"status": "countdown", ...}`; `403` not host; `409` already started | Host |
| GET | `/api/pipeline/runs?limit=20` | Pipeline run history | – | `200 {"runs": [{"id": 4, "source": "JSON: passages.json", "status": "done", "records_in": 4, "records_out": 0, "rejected": 4}]}` | Logged in |
| GET | `/api/pipeline/runs/latest`, `/api/pipeline/runs/<id>` | One run with stages and rejected rows | – | `200 {"id": 1, "stages": [{"name": "Acquire", "status": "done", "records_in": 0, "records_out": 28, "duration_ms": 0.2}, ...], "rejects": [...]}`; `404` | Logged in |
| POST | `/api/pipeline/runs` | Run the pipeline | `{"source": "sample"}`, `{"source": "quotes", "limit": 10}` or `{"source": "rows", "rows": [{"title": "...", "level": "", "content": "..."}], "dry_run": true}` | `201 {run}` (a failed source gives `"status": "failed"` with the reason) | Instructor |
| GET | `/api/dictionary/<word>` | Definition of a word (Free Dictionary API) | – | `200 {"word": "keyboard", "phonetic": "...", "meanings": [{"part_of_speech": "noun", "definitions": [...]}], "source": "Free Dictionary API (dictionaryapi.dev)"}`; `400`, `404`, `503` | Logged in |
| GET | `/api/quotes?limit=5` | Quotes (ZenQuotes API) | – | `200 {"quotes": [{"text": "...", "author": "..."}], "attribution": "Inspirational quotes provided by ZenQuotes API (https://zenquotes.io/)"}`; `503` | Logged in |

Try it with curl:

```
curl -c jar -H "Content-Type: application/json" -d '{"username":"alice","password":"student123"}' http://127.0.0.1:8000/api/session
curl -b jar http://127.0.0.1:8000/api/stats/summary
```

---

## 9. External APIs

Both APIs are called only from the server (`services/`), never from the browser. Neither needs a key, so nothing secret is stored. If one ever needed a key, it would go in `.env` only.

| API | Used for | Endpoint | Key | Timeout | Cache | When it fails |
|---|---|---|---|---|---|---|
| [Free Dictionary API](https://dictionaryapi.dev/) | Definitions of words a student mistyped (Result page, `GET /api/dictionary/<word>`) | `https://api.dictionaryapi.dev/api/v2/entries/en/<word>` | None | `TYPETRACK_API_TIMEOUT` (5 s) | 24 h per word; unknown words remembered | "No definition found" (404) or "The dictionary service is not reachable right now. Please try again later." (503) |
| [ZenQuotes API](https://zenquotes.io/) | Acquire source for new practice passages (Pipeline page, `python -m pipeline.run --source quotes`, `GET /api/quotes`) | `https://zenquotes.io/api/quotes` | None | 5 s | 1 h | The pipeline run is logged as failed at Acquire with "The quotes service is busy right now…"; nothing else breaks |

- `services/http_client.py` → `CachedJsonClient` adds the timeout, turns timeouts, connection errors, HTTP 429 rate limits and unreadable JSON into `ServiceUnavailableError` with a friendly message, and caches answers with a time limit.
- ZenQuotes asks free users to credit them. The Pipeline, Practice and typing pages show "Inspirational quotes provided by ZenQuotes API" with a link. The Result page credits the Free Dictionary API.
- **Payments:** none. TypeTrack does not collect money, so no payment provider is connected (section 8 of the requirements does not apply).
- Every external call is replaced by `unittest.mock.patch` in the tests (`tests/test_services.py`, `tests/test_api.py`), including timeout, failure, rate-limit and cache tests.

---

## 10. Install and run

You need Python 3.11 or newer and Git.

```
git clone https://github.com/YOUR-ACCOUNT/typing-speed-trainer.git
cd typing-speed-trainer
```

**Windows**

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip list
copy .env.example .env
python -m unittest discover -s tests -v
python app.py
```

**macOS / Linux**

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip list
cp .env.example .env
python -m unittest discover -s tests -v
python app.py
```

`python app.py` serves on **http://127.0.0.1:8000**. `flask --app app run --debug` also works and serves on http://127.0.0.1:5000. The first start creates `instance/typetrack.sqlite` and loads the sample data (section 12). Log in as `teacher` / `teacher123` or `alice` / `student123`.

**VS Code:** open the folder, accept the recommended extensions, choose **Python: Select Interpreter → .venv**, then press **F5 → Run TypeTrack (Flask)**. The launch menu also has **Run tests (unittest)** and **Run pipeline (dry run)**, and the Testing panel (beaker icon) finds the unittest tests.

| Command | What it does |
|---|---|
| `python app.py` or `flask run --port 8000` | Start the development server |
| `python -m scripts.seed` | Load the sample data (asks before replacing existing data; `--yes` to skip the question) |
| `python -m pipeline.run [--source csv\|json\|quotes] [--dry-run]` | Run the processing pipeline |
| `python -m unittest discover -s tests -v` | Run all tests |
| `python -m scripts.compare_slop` | Run the scoring tests on the AI slop and the engineered version |
| `python -m scripts.build_docs` | Regenerate `docs/architecture.html` and `docs/pipeline.md` from the code |
| `flask init-db` | Reset the database to the built-in texts only (no accounts) |

> **Windows "An attempt was made to access a socket in a way forbidden by its access permissions":** Windows reserved that port (Hyper-V, WSL, Docker). Use another one, for example `flask run --port 8080`.

---

## 11. Environment variables

Copy `.env.example` to `.env` (git ignores `.env`). On Render, set them under **Environment**. None is required for local development.

| Variable | Example | Required | Purpose |
|---|---|---|---|
| `TYPETRACK_ENV` | `production` | On Render | `production` requires `SECRET_KEY` and turns on secure cookies |
| `SECRET_KEY` | output of `python -c "import secrets; print(secrets.token_hex(32))"` | In production | Signs session cookies. Never commit it |
| `TYPETRACK_SECURE_COOKIES` | `1` | No | Send cookies over HTTPS only (default on in production) |
| `TYPETRACK_DATABASE` | `/var/data/typetrack.sqlite` | No | Path of the SQLite file (default `instance/typetrack.sqlite`) |
| `TYPETRACK_SEED_SAMPLE` | `1` | No | Load the sample data when the database has no users (default `1`; set `0` to start empty) |
| `TYPETRACK_PUBLIC_URL` | `https://typetrack.onrender.com` | No | Shown on the Architecture page |
| `TYPETRACK_REPO_URL` | `https://github.com/...` | No | Shown on the Architecture page |
| `TYPETRACK_API_TIMEOUT` | `5` | No | Seconds to wait for the external APIs |
| `TYPETRACK_PIPELINE_OUTPUT` | `data/processed` | No | Folder for `pipeline.log`, `last_run.json`, `rejects.csv` |

---

## 12. Database setup and sample data

The database is SQLite. Tables are created automatically on the first start (`trainer/schema.sql`, `trainer/race_schema.sql`, `trainer/pipeline_schema.sql`). Older databases are upgraded in place by `trainer/db.py` → `migrate` without losing data.

| Table | Main columns | Links |
|---|---|---|
| `users` | username, full_name, password_hash, role (`student`/`instructor`), class_code | – |
| `texts` | title, level, content, source (`built-in`/`csv`/`json`/`zenquotes`/`instructor`), attribution, difficulty | `created_by → users` |
| `results` | mode (`practice`/`test`), duration, wpm, raw_wpm, accuracy, typed/correct chars, elapsed_seconds, target_text, typed_text | `user_id → users`, `text_id → texts` |
| `char_errors` | expected_char, typed_char, count | `result_id → results` |
| `races` | code, kind (`room`/`ai`), level, difficulty, target_text, status, times | `host_id → users` |
| `race_players` | progress, mistakes, finished time, WPM, accuracy; bot name/WPM for AI players | `race_id → races`, `user_id → users` |
| `pipeline_runs` | source, status, records in/out, rejected, duration, dry_run | `triggered_by → users` |
| `pipeline_stages` | position, name, status, records in/out, rejected, duration_ms, message | `run_id → pipeline_runs` |
| `pipeline_rejects` | stage, row_number, title, reason | `run_id → pipeline_runs` |

**Load the sample data:** `python -m scripts.seed`. The server also does this automatically when the database has no users (`TYPETRACK_SEED_SAMPLE=1`). Render's free plan resets the file on every restart, so the live site always has data.

| Role | Count | Test login |
|---|---|---|
| Instructors | 20 (each with its own class code: CS101–CS104, IT201–IT204, IS301–IS304, EDU11, EDU12, ENG21, ENG22, BA101, BA102, HM201, HM202) | `teacher` / `teacher123` (Ms. Rivera, CS101) |
| Students | 60 (12 in CS101) | `alice` / `student123` (also `ben`, `carla`, `dan`) |

| Table | Rows after seeding |
|---|---|
| users | 80 |
| texts | 37 (12 built-in, 22 from the CSV pipeline run, 3 from the JSON run) |
| results | 591 |
| char_errors | 5,684 |
| races | 24 (12 room, 12 AI) |
| race_players | 54 |
| pipeline_runs | 4 (two imports and two dry runs that show the duplicate check) |
| pipeline_stages | 20 |
| pipeline_rejects | 39 |

All names and accounts are made up. Every password is stored as a Werkzeug hash, never as plain text. The sample passwords are only for testing; set `TYPETRACK_SEED_SAMPLE=0` for a real class.

---

## 13. Testing

Tests use only the built-in `unittest` and `unittest.mock`. Every test gets its own temporary database, and no test touches the network.

```
python -m unittest discover -s tests -v
python -m unittest discover -s tests -v 2> docs/test-results.txt
```

Latest run: **235 tests, all passing** ([`docs/test-results.txt`](docs/test-results.txt)).

![Test results](docs/screenshots/tests.png)

| File | What it covers |
|---|---|
| `tests/test_pipeline.py` | Each stage (Acquire, Validate, Clean, Process, Store) with a positive, a negative and a boundary case; sources; the recursive edit distance; the runner (failure skips later stages, dry run, output files, command line); inherited `execute()` and overridden `run()`/`check()`; `assertRaises` for every pipeline exception |
| `tests/test_models.py` | `Passage` constructor, private and protected attributes, statistics, difficulty formula, level boundaries; `PipelineReport` |
| `tests/test_services.py` | Free Dictionary and ZenQuotes clients with `unittest.mock.patch("services.http_client.requests.get")`: success, cache and expiry, 404, invalid words, timeout, connection error, 500, 429, bad JSON; overridden `parse()`; every service exception |
| `tests/test_api.py` | Every `/api` endpoint through the Flask test client: status codes 200/201/204/400/401/403/404/405/409/415/429/500/503 and the `{"error": ...}` format |
| `tests/test_seed_and_pages.py` | At least 20 users per role and 20 rows per table, hashed passwords, seed command with `input()`, auto-seed, migration of an old database, Pipeline/Architecture/Compare pages, docs staying in sync with the code |
| `tests/test_typing_logic.py` | WPM, accuracy, error analysis, `format_duration` |
| `tests/test_typing_flow.py`, `test_auth.py`, `test_security.py`, `test_instructor_features.py`, `test_charts.py`, `test_icons.py`, `test_race.py` | Practice and timed tests, accounts, CSRF, throttling, instructor tools, charts, icons, races (with a fake clock through `mock.patch.object`) |

GitHub Actions (`.github/workflows/tests.yml`) runs the same command on Python 3.11 and 3.12 for every push and pull request.

---

## 14. Deployment

The app is deployed on **Render** (free web service). `render.yaml` describes it, or set it up by hand:

| Setting | Value |
|---|---|
| Runtime | Python 3 |
| Build command | `pip install -r requirements.txt` |
| Start command | `waitress-serve --listen=0.0.0.0:$PORT app:app` |
| Environment | `TYPETRACK_ENV=production`, `SECRET_KEY=<random>`, `TYPETRACK_SECURE_COOKIES=1`, `TYPETRACK_SEED_SAMPLE=1`, `TYPETRACK_PUBLIC_URL=<your URL>` |

Steps: push to GitHub → Render **New → Blueprint** (uses `render.yaml`) or **New → Web Service** with the settings above → wait for the build → open the `onrender.com` URL.

Free-plan limits: the service sleeps after 15 idle minutes (the first visit takes about a minute to wake it), and the SQLite file is reset on every restart or deploy. Auto-seeding means the site always has sample data; real accounts made on the live site disappear after a restart. To keep data, add a paid persistent disk and set `TYPETRACK_DATABASE` to a path on it, or move to hosted PostgreSQL (planned). Login throttling is kept in memory, so run one process.

The AI slop version in `ai-slop/` is never deployed.

---

## 15. AI slop vs engineered

To show the difference between accepting an AI's first answer and engineering a feature, we kept the AI's first unreviewed answer to one short prompt ("Make a typing speed test website in Flask with a page that shows WPM and accuracy.") in [`ai-slop/`](ai-slop/). It is for comparison only and is never deployed. The **Compare** page (`/compare`) shows everything below.

| Before (AI slop) | After (engineered) |
|---|---|
| ![AI slop on desktop](docs/screenshots/compare-before-desktop.png) | ![TypeTrack on desktop](docs/screenshots/compare-after-desktop.png) |
| ![AI slop on a phone](docs/screenshots/compare-before-phone.png) | ![TypeTrack on a phone](docs/screenshots/compare-after-phone.png) |

**One feature compared: scoring a typing test.** The slop (`ai-slop/scoring.py`) counts space-separated words, compares whole words for accuracy, divides by zero when the time is 0, and stores whatever WPM the browser sends. The engineered version (`trainer/typing_logic.py` → `evaluate`, `trainer/main.py` → `submit`) scores per character on the server, saves every mistake, handles zero time and empty input, and rejects impossible speeds. The same 9 scoring tests run against both (`python -m scripts.compare_slop`): **engineered 9/9, AI slop 1/9** ([`docs/slop-test-results.txt`](docs/slop-test-results.txt)).

| Area | AI slop (before) | Engineered (after) |
|---|---|---|
| Code structure | One file; routes, data and logic mixed together | Packages: `trainer/`, `pipeline/`, `models/`, `services/`, `scripts/`; one module per job |
| Readability | Short names, magic numbers, no docstrings | Clear names, docstrings, constants for every rule |
| Validation | None on the server; trusts the browser | Every form, POST and PUT validated; five pipeline rule classes |
| Error handling | Crashes on zero time, blank input or a missing JSON field | Custom exceptions, `try/except/else/finally`, friendly messages, JSON errors |
| Security | Hard-coded secret key, no login, no CSRF, accepts any score | Hashed passwords, CSRF, login throttling, server-side scoring, secrets in `.env` |
| Accessibility | Emoji headings, low contrast, no labels | Labels on every field, focus rings, screen-reader announcements, good contrast |
| Responsiveness | Fixed 1200 px and 900 px widths; cut off on phones | Fluid layout from 320 px, phone menu, stacked tables, phone-sized charts |
| Performance | Scores kept in a Python list that grows forever | SQLite with indexes, cached API calls, partial redraws while typing |
| Tests | None | 235 unittest tests, mocked API calls, CI |
| Documentation | None | This README, the Architecture page, pipeline docs, endpoint table |

---

## 16. AI usage disclosure

We used **Claude (Anthropic)** as a coding assistant during this project. It helped:

- generate the first drafts of the TypeQuicker-style user interface, the race feature, the processing pipeline, the REST API, the service clients and the tests;
- convert the pytest tests to `unittest`;
- draft this README and the Architecture page;
- produce the deliberately unreviewed "AI slop" version in `ai-slop/` for section 15.

Every part was read, run and tested by the team before it was merged. We checked the external API details against the official pages (dictionaryapi.dev, zenquotes.io) and adjusted the difficulty thresholds from real passage scores. We are responsible for the code, and we can explain every file in the presentation. _(Edit this section so it matches exactly how your group used AI.)_

---

## 17. Contributors

| Name | GitHub username | Role | Main contributions |
|---|---|---|---|
| Justine Barlaan | `@your-username` | Project lead / full-stack developer | Flask app, database, deployment |
| _Member 2_ | `@username` | _Backend / pipeline_ | _e.g. pipeline stages and tests_ |
| _Member 3_ | `@username` | _Frontend / UI_ | _e.g. pages, responsive design, screenshots_ |
| _Member 4_ | `@username` | _Documentation / QA_ | _e.g. README, test runs, AI slop comparison_ |

Every member commits through their own GitHub account on a feature branch and merges with a pull request. See the repository's **Insights → Contributors** page.

License: MIT (see `LICENSE`).
