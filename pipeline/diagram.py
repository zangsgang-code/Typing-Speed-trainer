"""The pipeline diagram in Mermaid syntax. The README, docs/pipeline.md, the Pipeline
page and the Architecture page all use this one definition."""

MERMAID = """flowchart LR
  A["1. Acquire<br/>CSV upload, JSON, ZenQuotes API"] --> B["2. Validate<br/>5 rule classes"]
  B -->|valid| C["3. Clean<br/>fix quotes, drop duplicates"]
  B -->|invalid| X["Rejected rows<br/>pipeline_rejects, rejects.csv"]
  C -->|duplicate| X
  C --> D["4. Process<br/>difficulty score, level"]
  D --> E[("5. Store<br/>SQLite texts")]
  E --> F["REST API<br/>/api/texts, /api/pipeline/runs"]
  F --> G["Pages<br/>Practice, Pipeline, charts"]"""

STAGE_DESCRIPTIONS = (
    ("Acquire", "Reads rows from an uploaded CSV, a JSON file or the ZenQuotes API.", "CSV/JSON file or API response", "List of raw row dictionaries"),
    ("Validate", "Checks required fields, title and text length, level and keyboard-typeable characters.", "Raw rows", "Passage objects; bad rows rejected with a reason"),
    ("Clean", "Fixes curly quotes and spacing, removes exact duplicates (set) and near duplicates (recursive edit distance).", "Passage objects", "Unique, tidy passages"),
    ("Process", "Scores difficulty from word length, symbols, capitals and length, and fills in a missing level.", "Unique passages", "Passages with difficulty and level"),
    ("Store", "Saves the passages to the texts table and logs the run, its stages and every rejected row.", "Scored passages", "New practice texts and a pipeline run log"),
)
