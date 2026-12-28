# DataVial

**Live site:** https://datavial-latest.onrender.com (free hosting, so the first visit can take about a minute to load)

Turns raw patient records into one clean, private dataset that researchers can query.

The data is the [Coherent Data Set](https://registry.opendata.aws/synthea-coherent-data/) (MITRE, CC BY 4.0), using the four CSV files from the hackathon brief's download link. All patients are synthetic.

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

## Demo

```bash
python -m src.demo --data path/to/coherent-clinical-data-csv
```

It answers the research question, adds nine bad rows to a temporary copy of the data and shows what happens to each, then sends queries that try to single people out. The source folder is not changed. It needs about 700 MB of free temporary space.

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

### View the rejected rows

Run the pipeline first. The log is in the private store, `work/private.duckdb`, and this prints how many rows were rejected for each reason, then the first 20:

```bash
python -c "
import duckdb
con = duckdb.connect('work/private.duckdb', read_only=True)
con.sql('SELECT table_name, reason, count(*) AS row_count FROM audit.rejections GROUP BY ALL ORDER BY ALL').show()
con.sql('SELECT * FROM audit.rejections ORDER BY table_name, row_kind, row_number LIMIT 20').show()
"
```

To save the whole log as a CSV file, which holds row numbers and reasons but no patient details:

```bash
python -c "
import duckdb
con = duckdb.connect('work/private.duckdb', read_only=True)
con.sql('SELECT * FROM audit.rejections ORDER BY table_name, row_kind, row_number').write_csv('work/rejected_rows.csv')
"
```

## Normalization rules

Counts are for the supplied data. Altered rows are counted in `audit.changes`; removed rows join `audit.rejections`.

| Rule | What happens | Rows |
|---|---|---|
| Dates | Every date becomes a calendar date, taken as written | all |
| `blanked_impossible_stop_date` | `STOP` is invalid or before `START`: blank it, keep the row | 70 |
| `blanked_impossible_death_date` | Death is invalid, before birth or in the future: blank it, keep the row | 0 |
| `flagged_after_death` | Dated after the patient died: keep and flag | 141 medications, 2,065 observations |
| `replaced_with_generic_name` | Drug text becomes a list of generic ingredients, without brand, salt, dose or form | 371,210 |
| `flagged_unrecognised_drug_name` | Looks like a brand that is not listed: keep and flag | 0 |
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

## Query API

```bash
python -m src.api        # reads output/research.duckdb, serves http://127.0.0.1:8000
```

- `http://127.0.0.1:8000` explains the project.
- `http://127.0.0.1:8000/pipeline/` follows seven example rows through every stage as you scroll.
- `http://127.0.0.1:8000/try/` is where you ask questions. Pick **The research question** to see the brief's.
- `http://127.0.0.1:8000/docs` lists the endpoints. This page alone needs the internet, because FastAPI loads its styling from another site.

The research question from the command line:

```bash
curl -s http://127.0.0.1:8000/count -H 'Content-Type: application/json' -d '{"criteria": [
  {"type": "diagnosis", "code": "44054006"},
  {"type": "drug", "name": "metformin", "min_age_at_start": 18},
  {"type": "lab", "code": "4548-4", "above": 5.7, "after_first": "metformin"}
]}'
# {"patients":66}
```

| Endpoint | What it does |
|---|---|
| `POST /count` | Counts patients who meet all of 1 to 5 criteria (`diagnosis`, `drug`, `lab`) |
| `GET /codes/condition?search=diabetes` | Finds diagnosis codes. Use `observation` for lab tests |
| `GET /drugs` | Lists the generic drug names |
| `GET /total` | Counts everyone in the store, with the same limit of 10 |

The web pages use these same endpoints, so they can show nothing the API would refuse. They load nothing from other sites.

It returns only counts. It answers 403 when a count is refused and 422 when a query is not valid.

A count is refused when:

1. it is under 10, including 0; or
2. dropping any one criterion would add 1 to 9 patients. For example, if 215 patients take a drug and 214 of them also have a diagnosis, the second count is refused, because subtracting it from the first would describe one person.

Both refusals have the same wording, so the answer does not say which rule applied.

### Several queries that together reveal one person

The first two rules look at one query. Someone could still ask twice, such as for HbA1c above 5.7 and then above 5.8, and subtract. So there is a third rule, in `src/memory.py`:

3. a count is refused when its patients differ from those behind an earlier answer by 1 to 9 people.

To see it work, run the attack with the memory off and then on:

```bash
python -m src.attack
```

| Attack on the supplied data | Without memory | With memory |
|---|---|---|
| 70 queries, moving the HbA1c limit | 210 pairs of answers reveal a group under 10 | 0 |
| 91 queries, moving the age limit | 101 pairs reveal a group under 10 | 0 |

- **The order of questions matters.** An answer can be withheld because of what was asked before it. The research question and its steps count as already asked, so they are always answered.
- **Memory lasts until the API restarts** and is never written to disk. It allows 500 different answers.
- **On your own machine, everyone shares one memory.** The live site uses `--separate-visitors`, which gives each browser its own through a cookie, so strangers cannot block each other. Clearing the cookie resets it.

This does not catch everything. Before real use I would add, in this order:

1. **Named users and a query log.** Memory should follow a person, not a cookie, and last between restarts. It should also be checked across users, since two people can share answers.
2. **Fixed steps for lab limits and ages,** such as HbA1c in steps of 0.5, so limits cannot be moved a little at a time.
3. **Random noise with a total budget (differential privacy).** Comparing pairs misses cleverer combinations of three or more answers. Adding a little noise to each count, and limiting how much each project can ask in total, is the only one of these with a mathematical guarantee. The same query must always get the same noisy answer, or repeats would average the noise away.

The cost is accuracy: with noise, the answer above might be 64 or 69. The brief needs an exact count, so noise is not in this version. A refusal also gives away a little, because it hints that a small group exists.

## Live site

The `Dockerfile` packages the API, the web pages and the research store. The source data, the private store and the secret key are not in it. Run the pipeline first, then:

```bash
docker build -t datavial .
docker run --rm -p 8000:8000 datavial
```

- **Keep the image private.** Anyone who can download it gets the research store itself, with one row per event, not just counts.
- **The live site has no logins.** That is acceptable only because every patient in this data is synthetic. With real patients, it would first need the steps listed above.
- **To use another data folder,** run the pipeline on it and start the API on your own machine. By default the API accepts connections only from that machine.

## Web page source

The page is in `frontend/` (React, TypeScript, Tailwind). The built copy in `src/web/` is committed, so running DataVial does not need Node. To change the page:

```bash
cd frontend
npm install
npm run dev      # live preview; needs python -m src.api running too
npm run build    # updates src/web
```

The row counts on the landing and pipeline pages are for the supplied data and are written into the page. The research question's counts are asked of the API each time.

The search box and the hidden-text effect are from [Kokonut UI](https://kokonutui.com), and the funnel is from [Bklit UI](https://bklit.com). Both are MIT licensed and sit in `frontend/src/components/kokonutui` and `charts`.
