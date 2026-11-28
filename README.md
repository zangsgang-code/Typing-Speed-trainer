# TypeTrack: Typing Speed and Accuracy Trainer

A Flask web app where students practice typing, take timed tests, and see their words per minute (WPM), accuracy and most-missed keys. Instructors manage the practice texts and follow their class's progress and leaderboard.

**Stack:** Python, Flask, SQLite, Matplotlib, pytest

---

## 1. Open and run in VS Code

1. Open the `typing-speed-trainer` folder in VS Code (**File → Open Folder…**).
2. Install the recommended extensions when VS Code asks (Python, Python Debugger, Jinja).
3. Open a terminal (**Terminal → New Terminal**) and create a virtual environment:

   **Windows**
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

   **macOS / Linux**
   ```
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

4. Pick the interpreter: **Ctrl+Shift+P → Python: Select Interpreter → .venv**.
5. Start the app in one of these ways:
   - Press **F5** and choose **Run TypeTrack (Flask)**, or
   - Run `python app.py`, or
   - Run `flask run --port 8000` in the terminal.
6. Open **http://127.0.0.1:8000** in your browser.

> **Windows error "An attempt was made to access a socket in a way forbidden by its access permissions"**
> Windows has blocked that port, often because Hyper-V, WSL or Docker reserved it. Use another port, for example `flask run --port 8080`.
> To see which ports are blocked, run `netsh interface ipv4 show excludedportrange protocol=tcp`.

The SQLite database (`instance/typetrack.sqlite`) is created automatically the first time the app starts. It comes with practice texts and demo accounts.

### Demo accounts

| Role       | Username                     | Password     |
|------------|------------------------------|--------------|
| Instructor | `teacher`                    | `teacher123` |
| Student    | `alice`, `ben`, `carla`, `dan` | `student123` |

All demo users are in class **CS101**, and the demo students already have about two weeks of results, so the charts and leaderboard have data in them.

### Reset the database

```
flask init-db             
flask init-db --no-demo   
```

The first command rebuilds the database with demo data. The second rebuilds it with only the practice texts and no users.

---

## 2. Run the tests

```
pytest
```

You can also use the **Testing** panel (beaker icon) in VS Code, or press F5 and choose **Run tests (pytest)**.

---

## 3. Features

| Feature | Where to find it |
|---|---|
| Practice texts by level (beginner, intermediate, advanced) | **Practice** page |
| Timed typing tests (30, 60 or 120 seconds) | **Timed Test** page |
| Live WPM, accuracy, error count and timer while typing | Typing screen |
| WPM and accuracy computed on the server | Result page |
| Error analysis by character (expected key, typed key, count) | Result page, Dashboard, History |
| Progress history with Matplotlib charts | **History** page |
| Class leaderboard (best test WPM, 80%+ accuracy to qualify) | **Leaderboard** page |
| Class overview, per-student detail, class error chart | Instructor **My Class** page |
| Add, edit and delete practice texts | Instructor **Practice Texts** page |

### How scores are calculated

- A "word" is **5 characters**, including spaces and punctuation.
- **WPM** = (correct characters ÷ 5) ÷ minutes
- **Raw WPM** = (all typed characters ÷ 5) ÷ minutes
- **Accuracy** = correct characters ÷ typed characters × 100
- Each wrong character is saved as a pair (expected key, typed key), which powers the error analysis.

### Fair-play checks

- Each typing session gets a one-time token stored in the server session, so results cannot be submitted twice or forged without starting a session.
- The server compares the time the browser reports against its own clock, and caps timed tests at their length.
- Results faster than 250 raw WPM are rejected, and pasting is blocked in the typing box.

---

## 4. Project structure

```
typing-speed-trainer/
├── app.py                     Entry point (flask run / python app.py)
├── config.py                  Settings: levels, test lengths, leaderboard rules
├── requirements.txt
├── pytest.ini
├── .vscode/                   Run/debug configs and editor settings
├── instance/                  SQLite database (created automatically)
├── trainer/
│   ├── __init__.py            App factory, blueprints, error pages
│   ├── db.py                  SQLite connection, init-db command, demo data
│   ├── schema.sql             Tables: users, texts, results, char_errors
│   ├── seed_data.py           Practice texts and demo accounts
│   ├── typing_logic.py        WPM, accuracy, per-character comparison
│   ├── queries.py             All database reads and writes
│   ├── charts.py              Matplotlib progress and error charts (PNG)
│   ├── auth.py                Register, log in, log out, access control
│   ├── main.py                Dashboard, practice, timed tests, results
│   ├── stats.py               History, leaderboard, chart images
│   ├── instructor.py          Class overview, student detail, text management
│   ├── templates/             Jinja HTML pages
│   └── static/
│       ├── css/style.css      All styling
│       └── js/typing.js       Live typing screen (highlighting, timer, stats)
└── tests/
    ├── conftest.py            Test app with a temporary database
    ├── test_typing_logic.py   WPM, accuracy and error analysis
    ├── test_auth.py           Registration, login, protected pages
    ├── test_typing_flow.py    Practice, tests, results, leaderboard, instructor
    └── test_charts.py         Chart rendering and chart permissions
```

---

## 5. Pages

| URL | Who | Purpose |
|---|---|---|
| `/` | Everyone | Landing page |
| `/auth/register`, `/auth/login` | Everyone | Accounts (students join with a class code) |
| `/dashboard` | Students | Summary stats, progress chart, keys to work on |
| `/practice` | Logged in | Practice texts grouped by level |
| `/test` | Logged in | Choose a level and length for a timed test |
| `/results/<id>` | Owner or their instructor | Score, character-by-character review, error table |
| `/history` | Logged in | All sessions plus progress and error charts |
| `/leaderboard` | Logged in | Class ranking with level and period filters |
| `/instructor/` | Instructors | Class overview and class-wide error analysis |
| `/instructor/students/<id>` | Instructors | One student's full history |
| `/instructor/texts` | Instructors | Manage practice texts |
