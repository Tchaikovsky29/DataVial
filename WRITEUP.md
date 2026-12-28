# DataVial: one-page summary

**Live site:** https://datavial-latest.onrender.com

**Answer: 66 patients.** 215 patients started metformin. All were 18 or over and have type 2 diabetes. 206 had a later HbA1c, and 66 had one above 5.7%. Counting same-day tests would give 70.

## Design

Four CSV files go in, one research store comes out, and a query API returns counts from it. It is Python and DuckDB, and a full run takes about 10 seconds.

1. **Ingestion.** Every row is accepted or logged once with a reason. The run stops if the totals do not add up. I removed 1,249 exact duplicates.
2. **Normalization.** Dates stay as written, drugs become generic ingredients, and each lab test has one unit. The main trap was 12,773 globulin rows labelled g/L whose values only make sense as g/dL. So I corrected the label instead of converting the number. I also removed 2,144 ECG images, because I cannot check an image for identifying details.
3. **Privacy.** The research store is a new file. Each patient has one made-up ID, from a keyed hash, which stands in for their name, address and every ID number. All of a patient's dates move back by the same 1 to 365 days (bonus). Birth dates are replaced by exact age at each event, so shifting cannot change who was 18.
4. **Query API.** It counts by diagnosis, drug and lab value, and refuses counts under 10.

**Beyond the brief: refusing by subtraction.** If 215 patients take a drug and 214 of them also have a diagnosis, subtracting describes one person. So I refuse a count when dropping one criterion would add 1 to 9 patients. The API also remembers its answers, and refuses one whose patients differ from an earlier answer's by 1 to 9. The brief only asks for a written plan for this. In my own attack of 70 queries, 210 pairs of answers revealed a small group without the memory, and none did with it.

**My extra feature: a website.** It has a query builder, one-click attempts to single someone out, and a page that follows seven invented rows through the pipeline as you scroll. The scrolling page was my idea, to show the whole flow.

**Bad inputs.** The demo adds nine bad rows to a copy of the data, for a patient who only lacks a high HbA1c. Eight are rejected and one is correctly converted. The answer stays at 66.

## Limits

- The memory compares pairs of answers, not cleverer combinations, and on the live site clearing cookies resets it. The README has the rest of my plan: logins and a query log, fixed steps, then noise with a budget.
- The research store has one row per event. An unusual history could single someone out, so it should be reached only through the API.
- Brand-only drug names are mapped by hand, and only eight lab tests have a believable-range check.

## Left out, and why

- **User accounts:** too much for 24 hours. The live site is open only because the patients are synthetic; real data would need logins first.
- **Random noise:** the brief needs an exact count.
- **Merging patients who share an SSN:** their names or birth dates differ.

## AI log

**Used for:** Copilot wrote most of the code, tests, website and documents. I set the direction, tested the results and asked for changes.

| What was wrong | How I found it | What changed |
|---|---|---|
| My early notebook said no lab test has mixed units | Grouping by code alone showed five | Added the unit rules above |
| The notebook planned to convert dates to UTC | Re-reading the brief | Dates stay as written |
| AI code failed on a store made by another DuckDB version | Running it on the real data | Every run rebuilds from scratch |
| The AI's demo mixed line endings and crashed the CSV reader | The demo's own test | Fixed it, and unreadable files now give a clear error |
| The AI's chart showed the first filter as 100% of patients | Looking at the page: not everyone has diabetes | The chart starts from all 3,539 patients |
