# DataVial

Turns raw patient records into one clean, private dataset that researchers can query.

**Status:** ingestion, normalization and privacy are built. The query API is next.

## Run

```bash
conda create -n dv python=3.10   # first time only
conda activate dv
pip install -r requirements.txt
python -m src --data path/to/coherent-clinical-data-csv
python -m pytest
```

`--data` accepts any folder with the same four files. It writes two folders:

- `output/research.duckdb` (change with `--output`): the research store, with no identifying details.
- `work/` (change with `--work`): the private store and the secret key. **It contains identifiers, so never share it.**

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
- **Names, addresses, ID numbers and encounter IDs** are not copied into the normalized tables. Patient IDs are replaced in the next stage.

## Privacy rules

| What | How |
|---|---|
| Patient ID | Replaced by a made-up ID, a keyed hash (HMAC-SHA256) of the original |
| Names, addresses, SSN, licence, passport, encounter and payer IDs, birthplace, coordinates | Left out. The made-up patient ID stands in for all of them |
| Dates | Each patient's dates all move back by the same 1 to 365 days, so the gaps between events are unchanged |
| Birth date | Left out. Each event has the patient's exact age instead, with 90 and over stored as 90 |
| Race and ethnicity | `withheld` where fewer than 10 patients share the same gender, race and ethnicity (17 patients) |
| Text results, drug names and code descriptions | `withheld` or left out when fewer than 10 patients share them, which also stops a name typed into a text field |
| Row numbers and row order | Removed, so rows cannot be matched to the source files |

- **Stable IDs:** the key is created on the first run in `work/secret.key`. Keep it and later runs give the same IDs and shifts; delete it and they all change.
- **Final check:** before the store is published, all its text is searched for every patient's ID numbers, address and full name. Any match stops the run and nothing is published.
- **Known limits:** the store still has one row per event, so an unusual medical history could single someone out. Share it only through the query API. A long record can also show that someone is over 90, because it can start at age 0.
