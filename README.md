# TypeTrack: Typing Speed and Accuracy Trainer

A Flask web app where students practice typing, take timed tests, and see their words per minute (WPM), accuracy and most-missed keys. Instructors manage the practice texts and follow their class's progress and leaderboard.

**Stack:** Python, Flask, Flask-WTF (CSRF), SQLite, Matplotlib, pytest, waitress (production server)

---

## 1. Open and run in VS Code

1. Open the `typing-speed-trainer` folder in VS Code (**File → Open Folder…**).
2. Install the recommended extensions when VS Code asks (Python, Python Debugger, Jinja).
3. Open a terminal (**Terminal → New Terminal**) and create a virtual environment:

   **Windows**
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements-dev.txt
   ```

   **macOS / Linux**
   ```
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements-dev.txt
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

The SQLite database (`instance/typetrack.sqlite`) is created automatically the first time the app starts. It starts with the 12 practice texts and no accounts.

### Create the first accounts

1. **Instructor:** open **Create account**, choose **Instructor** and pick a new class code (for example `CS101`). Each class code belongs to one instructor, so a code that is already taken is refused.
2. **Students:** they open **Create account**, choose **Student** and enter the class code the instructor gave them.

### Running in production

Set the environment variables below (see `.env.example`), then start the app with waitress instead of the Flask development server:

| Variable | Purpose |
|---|---|
| `TYPETRACK_ENV=production` | Strict mode: `SECRET_KEY` is required, secure cookies |
| `SECRET_KEY` | Long random string that signs session cookies (the app refuses to start without it) |
| `TYPETRACK_SECURE_COOKIES` | Defaults to on in production. Set to `0` only if you are not serving over HTTPS |
| `TYPETRACK_DATABASE` | Path of the SQLite file (default `instance/typetrack.sqlite`) |

```
waitress-serve --listen=0.0.0.0:8000 app:app
```

Put it behind an HTTPS reverse proxy. Login throttling is kept in memory, so run a single process (or add a shared store) if you scale out.

### Reset the database

```
flask init-db
```

This deletes every account, result and race and starts again with only the practice texts. Use it with care.

---

## 2. Run the tests

```
pytest
```

CI runs the same command on every push and pull request (`.github/workflows/tests.yml`). You can also use the **Testing** panel (beaker icon) in VS Code, or press F5 and choose **Run tests (pytest)**.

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
| Class leaderboard (best test WPM, 80%+ accuracy and at least 50 typed characters to qualify) | **Leaderboard** page |
| Class overview, per-student detail, class error chart | Instructor **My Class** page |
| Add, edit and delete practice texts (only your own or shared ones) | Instructor **Practice Texts** page |
| Reset a student's password or remove a student | Student detail page |
| Export the class's results as CSV | Instructor **My Class** page |
| Change your own password | **Password** link in the header |
| Show or hide what you type in any password box | Log in, Create account, Password pages |
| Works on phones, tablets and desktops (menu button, stacked tables, phone-sized charts) | Every page |
| Paginated history and student lists | History, My Class, student detail |
| Race friends in a private room with a party code or invite link (up to 6 players) | **Race** page |
| Race against an AI opponent on Easy, Normal or Hard | **Race** page |

### How scores are calculated

- A "word" is **5 characters**, including spaces and punctuation.
- **WPM** = (correct characters ÷ 5) ÷ minutes
- **Raw WPM** = (all typed characters ÷ 5) ÷ minutes
- **Accuracy** = correct characters ÷ typed characters × 100
- Each wrong character is saved as a pair (expected key, typed key), which powers the error analysis.

### Typing races

Open **Race** in the top menu. There are three ways to play:

1. **Create a room.** You get a 6-character party code (for example `K7P2QX`). Share the code, or press **Copy invite link** and send the link. Up to 6 players can join.
2. **Join with a code.** Type the code a friend gave you, or open their invite link.
3. **Race against AI.** Pick a difficulty:

   | Difficulty | AI typing speed | AI accuracy |
   |---|---|---|
   | Easy | 26–34 WPM | 90–94% |
   | Normal | 50–60 WPM | 94–97% |
   | Hard | 82–95 WPM | 97–99.5% |

The host presses **Start race**. After a 3-second countdown everyone types the same passage, and each player's car moves along the track as they type correctly. A mistake must be fixed with Backspace before you can move on. The race ends when every player has finished or after 3 minutes. Places, WPM, accuracy and times are shown at the end, and **Rematch** opens a new room that the other players can join with one click.

Race results are kept separately from your practice and test history, so they do not change your dashboard, history or the class leaderboard. The race tables are added automatically the first time the new version starts, so existing databases keep all their data.

### Fair-play checks

- Each typing session gets a one-time token stored in the server session, so results cannot be submitted twice or forged without starting a session.
- The server compares the time the browser reports against its own clock, and caps timed tests at their length.
- Results faster than 250 raw WPM are rejected, and pasting is blocked in the typing box.
- Tests shorter than 50 typed characters never reach the leaderboard.
- In races the server only counts correctly typed characters, times every player with its own clock, and ignores progress faster than 250 WPM.

These checks make casual cheating harder but cannot prove a human typed the text: the browser reports what was typed, and the server only sees the final result. Treat leaderboard scores as friendly competition rather than proof.

### Security

- CSRF tokens on every form (Flask-WTF); logout is POST-only.
- Login throttling: 5 failed attempts lock a username and address out for 5 minutes.
- Passwords are hashed and must be at least 8 characters. Users can change their own, and instructors can reset a student's.
- Each class code belongs to the instructor who created it, so nobody can sign up as an instructor for someone else's class. Instructors can only edit or delete their own practice texts.
- Sessions expire after 12 hours, and cookies are HttpOnly and SameSite=Lax (Secure in production).
- CSV exports neutralise spreadsheet formulas.

---

## 4. Project structure

```
typing-speed-trainer/
├── app.py                     Entry point (flask run / python app.py)
├── config.py                  Settings: levels, test lengths, leaderboard rules
├── requirements.txt           Runtime dependencies
├── requirements-dev.txt       Adds pytest
├── .env.example               Production environment variables
├── .github/workflows/         CI: runs pytest
├── LICENSE                    MIT
├── pytest.ini
├── .vscode/                   Run/debug configs and editor settings
├── instance/                  SQLite database (created automatically)
├── trainer/
│   ├── __init__.py            App factory, blueprints, error pages
│   ├── db.py                  SQLite connection, init-db command
│   ├── schema.sql             Tables: users, texts, results, char_errors
│   ├── seed_data.py           The 12 built-in practice texts
│   ├── typing_logic.py        WPM, accuracy, per-character comparison
│   ├── queries.py             All database reads and writes
│   ├── charts.py              Matplotlib progress and error charts (PNG)
│   ├── auth.py                Register, log in/out, throttling, change password
│   ├── pagination.py          Page helper and page_url template function
│   ├── main.py                Dashboard, practice, timed tests, results
│   ├── stats.py               History, leaderboard, chart images
│   ├── instructor.py          Class overview, student management, CSV export, texts
│   ├── race.py                Race pages: lobby, rooms, join, start, progress, rematch
│   ├── race_engine.py         Race rules: party codes, AI opponents, places, time limits
│   ├── race_schema.sql        Tables: races, race_players
│   ├── templates/             Jinja HTML pages
│   └── static/
│       ├── css/style.css      All styling
│       ├── js/typing.js       Live typing screen (highlighting, timer, stats)
│       └── js/race.js         Live race screen (track, countdown, typing, results)
└── tests/
    ├── conftest.py            Test app with a temporary database
    ├── sample_data.py         Sample teacher, students and results used only by the tests
    ├── test_typing_logic.py   WPM, accuracy and error analysis
    ├── test_auth.py           Registration, login, protected pages
    ├── test_security.py       CSRF, throttling, sign-up rules, passwords, redirects
    ├── test_instructor_features.py  Ownership, reset/remove, pagination, CSV
    ├── test_typing_flow.py    Practice, tests, results, leaderboard, instructor
    ├── test_charts.py         Chart rendering and chart permissions
    └── test_race.py           Rooms, invite codes, AI difficulties, places, rematch
```

---

## 5. Pages

| URL | Who | Purpose |
|---|---|---|
| `/` | Everyone | Landing page |
| `/auth/register`, `/auth/login` | Everyone | Accounts (students join with a class code, instructors create a new class code) |
| `/auth/password` | Logged in | Change your password |
| `/dashboard` | Students | Summary stats, progress chart, keys to work on |
| `/practice` | Logged in | Practice texts grouped by level |
| `/test` | Logged in | Choose a level and length for a timed test |
| `/results/<id>` | Owner or their instructor | Score, character-by-character review, error table |
| `/history` | Logged in | All sessions plus progress and error charts |
| `/leaderboard` | Logged in | Class ranking with level and period filters |
| `/instructor/` | Instructors | Class overview and class-wide error analysis |
| `/instructor/students/<id>` | Instructors | One student's full history, password reset, removal |
| `/instructor/export.csv` | Instructors | Download class results as CSV |
| `/instructor/texts` | Instructors | Manage practice texts |
| `/race/` | Logged in | Create a room, join with a code, or race the AI |
| `/race/<code>` | Logged in | The race room: invite code, track, countdown, typing, results |

## 6. Known limitations and future improvements

### Known limitations

- **Single process only.** Login throttling is stored in memory, so running several server processes would give each its own counter.
- **SQLite database.** Simple and file-based, but not designed for many users writing at the same time.
- **Fair-play checks are not proof.** The server checks timing and speed, but it cannot confirm a human typed the text.
- **Races refresh by polling.** Players' progress updates at short intervals rather than in true real time.
- **English practice texts only.** The 12 built-in texts are in English.

### Future improvements

- Support PostgreSQL or MySQL for larger classes
- Use WebSockets for smoother real-time races
- Add practice texts in other languages
- Add a keyboard heatmap of most-missed keys
- Add dark mode
- Let instructors create assignments with deadlines