# TypeTrack processing pipeline

Practice passages go through five stages before students can type them.
Each stage is a class in `pipeline/` that overrides `PipelineStage.run()`;
`pipeline/run.py` runs them in order and logs records in, records out,
rejected rows and run time (database tables `pipeline_runs`, `pipeline_stages`,
`pipeline_rejects`, plus `data/processed/pipeline.log`, `last_run.json` and `rejects.csv`).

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

| # | Stage | What it does | Input | Output |
|---|---|---|---|---|
| 1 | Acquire | Reads rows from an uploaded CSV, a JSON file or the ZenQuotes API. | CSV/JSON file or API response | List of raw row dictionaries |
| 2 | Validate | Checks required fields, title and text length, level and keyboard-typeable characters. | Raw rows | Passage objects; bad rows rejected with a reason |
| 3 | Clean | Fixes curly quotes and spacing, removes exact duplicates (set) and near duplicates (recursive edit distance). | Passage objects | Unique, tidy passages |
| 4 | Process | Scores difficulty from word length, symbols, capitals and length, and fills in a missing level. | Unique passages | Passages with difficulty and level |
| 5 | Store | Saves the passages to the texts table and logs the run, its stages and every rejected row. | Scored passages | New practice texts and a pipeline run log |

## Run it

```
python -m pipeline.run                        # data/raw/passages.csv
python -m pipeline.run --source json          # data/raw/passages.json
python -m pipeline.run --source quotes        # ZenQuotes API
python -m pipeline.run --dry-run              # run every stage, save nothing
```

Instructors can also run it from the **Pipeline** page (`/pipeline`), upload their own CSV there,
or call `POST /api/pipeline/runs`. The page shows each stage of the last run with its status,
records in and out, rejected rows and run time.
