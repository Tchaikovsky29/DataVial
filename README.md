# DataVial

Turns raw patient records into one clean, private dataset that researchers can query.

**Status:** stage 1 (ingestion and rejection log) is built. Normalization, privacy and the query API are next.

## Run

```bash
conda create -n dv python=3.10   # first time only
conda activate dv
pip install -r requirements.txt
python -m src --data path/to/coherent-clinical-data-csv
python -m pytest
```

`--data` accepts any folder with the same four files. The store goes to `work/private.duckdb` (change it with `--work`). **It still contains identifiers, so never share it.**

## Ingestion rules

Every row read is either accepted or logged once in `audit.rejections`, under the first rule it fails. The run stops if the totals do not add up.

| Reason | Rule |
|---|---|
| `malformed_line` | Not valid CSV for the file's header |
| `missing_required_value` | Blank patient, date, code, medication name or observation value |
| `invalid_date` | Not `YYYY-MM-DD` or an ISO timestamp, or not a real date or time |
| `date_in_future` | Later than the day of the run |
| `non_numeric_value` | A `numeric` observation whose value is not a finite number |
| `conflicting_patient_id` | One patient ID with different details; all its rows are rejected |
| `unknown_patient` | The patient is not in `patients.csv` |
| `patient_was_rejected` | The patient is in `patients.csv` but was rejected |
| `before_birth` | Dated before the patient was born |
| `exact_duplicate` | Matches an earlier row in every column; the first is kept |

- Dates are compared as written, with no time zone conversion.
- Other blank fields are kept as blank. A blank `STOP` or `DEATHDATE` is not an error.
- The log stores the row number, reason and column, never the value, so it holds no identifying details.
- `row_kind` says how to read `row_number`: `record` counts the data rows that loaded, starting at 1; `line` is the line in the file, used for malformed lines.
