# DataVial

Turns raw patient records into one clean, private dataset that researchers can query.

**Status:** ingestion and normalization are built. Privacy and the query API are next.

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

## Normalization rules

Counts are for the supplied data. Altered rows are counted in `audit.changes`; removed rows join `audit.rejections`.

| Rule | What happens | Rows |
|---|---|---|
| Dates | Every date becomes a calendar date, taken as written | all |
| `blanked_impossible_stop_date` | `STOP` is invalid or before `START`: blank it, keep the row | 70 |
| `blanked_impossible_death_date` | Death is invalid, before birth or in the future: blank it, keep the row | 0 |
| `flagged_after_death` | Dated after the patient died: keep and flag | 141 medications, 2,065 observations |
| `replaced_with_generic_name` | Drug text becomes a list of generic ingredients, without brand, salt, dose or form | 371,210 |
| `flagged_unrecognised_drug_name` | Looks like a brand we do not list: keep and flag | 0 |
| `standardised_unit_spelling` | Same unit, different spelling, e.g. `[iU]/L` to `U/L` | 105 |
| `corrected_unit_label` | The label is wrong but the number is right (see below) | 27,413 |
| `converted_unit` | The number is converted, e.g. HbA1c mmol/mol to % | 0 |
| `unexpected_unit` | No rule for this unit on this test: reject | 0 |
| `implausible_value` | Outside the believable range, for tests that have one: reject | 0 |
| `non_numeric_value` | A listed lab test whose value is not a number: reject | 0 |
| `uncheckable_text_value` | Text over 200 characters, here ECG images, could hide identifying details: remove | 2,144 |

- **Corrected labels:** 12,773 globulin rows say `g/L`, but their values (2.0 to 3.5) only make sense as `g/dL`. 14,640 eGFR rows say `mL/min`, but their LOINC code is defined per 1.73 m2.
- **One unit per test** is set in `src/reference/lab_tests.csv`. A test that is not listed uses the unit most of its rows have, and rows in other units are rejected.
- **Brand-only products** such as Mirena are mapped by hand in `src/drug_names.py`. Add new brands there.
- **Names, addresses, ID numbers and encounter IDs** are not copied into the normalized tables. Patient IDs are still the originals until the privacy stage.
