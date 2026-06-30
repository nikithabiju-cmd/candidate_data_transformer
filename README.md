# Nexus Candidate Data Transformer (Eightfold AI Intern Assignment)

A highly robust, deterministic, and explainable data pipeline built in Python to ingest, normalize, resolve, and project candidate profiles from structured (Recruiter CSV) and unstructured (GitHub API / Cache profiles) sources.

This project is built for the **Eightfold Engineering Intern (Jul-Dec 2026)** assignment.

---

## ⚡ Core Engine Features

1. **Deterministic Pipeline**: Guarantees identical output for identical input by using clear, rule-based operations and structured matching keys.
2. **Modular Architecture (Nexus Engine)**:
   - **Parser Layer**: Ingests structured CSV columns (`name`, `email`, `phone`, `current_company`, `title`) and unstructured GitHub API payloads. Offers local offline profile cache for high reliability.
   - **Canonicalization Engine**: Formats phone numbers to strict **E.164** standard, maps locations to **ISO-3166-1 alpha-2** country codes, normalizes dates to **YYYY-MM**, and maps raw skills to a canonical technology taxonomy dictionary.
   - **Entity Resolution Layer**: Resolves duplicates across source systems using deterministic linkage rules (exact email, exact phone, or Jaro-Winkler fuzzy name + company match).
   - **Provenance & Confidence Engine**: Attributes every field back to its origin and logs the extraction method. Computes candidate profile confidence based on source authority weights.
   - **Runtime Projection Layer**: Reshapes the final profile dynamically using an external JSON config mapping (e.g. `emails[0]`, `skills[].name`) and implements error/omit/null behaviors for missing data.

---

## 📁 Repository Directory Structure

```text
d:\eightfold/
├── nexus_transformer/          # Core package containing engine components
│   ├── __init__.py
│   ├── parser.py              # Raw CSV and GitHub profile parsers
│   ├── normalizer.py          # E.164, YYYY-MM, ISO, and skill canonicalization
│   ├── resolver.py            # Entity resolution, priority merge, provenance logs
│   └── projector.py           # Configuration-driven remapping and validation
├── mock_data/                 # Local offline test database
│   ├── recruiter_sample.csv   # Sample tabular candidates database
│   └── github_cache/          # Offline GitHub API mock profiles (json)
├── tests/                     # Unit test suite
│   └── test_pipeline.py
├── main.py                    # Command-Line Interface (CLI) entrypoint
├── app.py                     # Streamlit Interactive Dashboard UI
├── config_example.json        # Example runtime custom output config
├── output_default.json        # Merged candidate result under default schema
├── output_projected.json      # Merged candidate result under custom config schema
└── README.md                  # Execution instructions and architecture summary
```

---

## 🚀 Execution Instructions

First, install the project dependencies:
```bash
pip install reportlab streamlit requests pandas pypdf
```

### 1. Running the Pipeline via CLI
Run the pipeline on sample inputs to output the standard canonical schema:
```bash
python main.py --csv mock_data/recruiter_sample.csv --github nikithabiju006,jane_doe --output output_default.json
```

Apply the runtime projection configuration:
```bash
python main.py --csv mock_data/recruiter_sample.csv --github nikithabiju006,jane_doe --config config_example.json --output output_projected.json
```

**Options:**
- `--csv`: Path to CSV file.
- `--github`: Comma-separated usernames or profile URLs.
- `--config`: Path to custom projection config.
- `--output`: Path to save JSON output.
- `--live`: (Optional flag) Query live GitHub API endpoints.

### 2. Launching the Interactive Web Dashboard UI
To view candidate profiles, customize projection settings, inspect provenance logs, and download outputs visually, launch the Streamlit dashboard:
```bash
streamlit run app.py
```

### 3. Running the Test Suite
Verify parser validations, normalizers, entity resolution, and edge cases:
```bash
python tests/test_pipeline.py
```

---

## 🛠️ Edge Cases Handled
1. **Transposed Phone Formats**: Strips extraneous syntax and normalizes numbers to E.164. Pre-pends region dialing code based on country location context.
2. **Name Permutations**: Links name variations (e.g. `Nikitha Biju` vs `Nikitha B.`) by matching email, phone, or current employer.
3. **Timeline Conflicts**: Prioritizes jobs by chronologically ordering experiences or matching Source Authority weightings.
4. **Missing Values**: Configurable `on_missing` behavior handles absent fields gracefully by omitting them, raising error exceptions, or setting them to null.

