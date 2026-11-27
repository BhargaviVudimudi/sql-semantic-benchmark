# sql-semantic-benchmark

Measures whether writing your data definitions down actually makes AI generated
SQL more accurate, and by how much.

The answer is yes, by about eight times, but only for the questions the
definitions cover. And a longer, more complete, more factually correct version
of the same document scored half as well. A fourth version isolates why: it was
the new material, not the corrections, and removing it recovered five of the six
lost questions without breaking anything.

Every number below is produced by `05_report.py` from the raw result files in
`results/`. Nothing here is typed by hand.

---

## The question

Ask a model a question in plain English. "What is the loss payment amount of
each claim, by claim number?" It has to turn that into SQL and run it.

Given only the schema, it mostly fails, because column names do not say what
they mean. This database has both `Company_Claim_Number` and `Claim_Identifier`.
Which one is the claim number? The model guesses, and a guess that runs without
error is worse than one that crashes.

The claim people make is that writing the meaning down somewhere a machine can
read it fixes this. That claim is usually made by companies selling semantic
layers. This repository tests it on a published benchmark with a local model, so
the numbers can be checked.

## Result

```
Accuracy by quadrant
  quadrant     n           bare           v1           v2           v3           v4
  LQLS        13    1/13   7.7%  5/13  38.5%  8/13  61.5%  3/13  23.1%  8/13  61.5%
  HQLS        10    2/10  20.0%            -  2/10  20.0%  2/10  20.0%  2/10  20.0%
  LQHS         9     0/9   0.0%            -   0/9   0.0%   0/9   0.0%   0/9   0.0%
  HQHS        10    0/10   0.0%            -  0/10   0.0%  0/10   0.0%  0/10   0.0%
  ALL         42    3/42   7.1%  5/13  38.5% 10/42  23.8%  5/42  11.9% 10/42  23.8%
```

`bare` is the schema alone. The rest add a context document:

| | size | what it is |
|---|---|---|
| `v1` | 3.7 KB | first attempt |
| `v2` | 5.1 KB | `v1` plus a list of columns that do not exist |
| `v3` | 12.3 KB | four new subject areas, three corrections, written without seeing the questions |
| `v4` | 5.3 KB | `v2` plus only `v3`'s corrections, none of its additions |

Same model, same database, same questions, temperature zero throughout. `v1` was
only run on the LQLS questions, so its ALL row is not comparable to the others.

Four things come out of this.

### 1. Writing the definitions down works

On the questions the document covers, 7.7% to 61.5%. Eight times the baseline,
from a 5 KB text file, with the model and the database held constant.

The document contains nothing clever. Mostly sentences like this:

> "claim number" is `Claim.Company_Claim_Number`. It is never
> `Claim_Identifier` and there is no column called `Claim_Number`.

**Naming the wrong column is what worked, not defining the right one.** `v1`
already said:

> "claim number" is `Claim.Company_Claim_Number`, not `Claim_Identifier`.

A correct definition, and one wrong option ruled out. The model then invented
`Claim_Number`, a name `v1` had never mentioned, and failed all four claim-money
questions on it.

`v2` changed three things. It added "and there is no column called
`Claim_Number`" to that line, listed `Claim.Claim_Number` in a section called
"Columns that do not exist", and repeated the rule a third time inside the
claim-amounts section where it is actually needed. All four questions passed.

That is the whole 38.5% to 61.5% step. Ruling out the specific wrong answer by
name, and saying it again at the point of use, beat stating the right answer
once.

`v2` also broke one question `v1` got right, the premium-by-coverage-period one.
Even the version that improved things regressed something, which is worth
holding on to before reading the next section.

### 2. It works only as far as its coverage reaches

The three quadrants the document does not address did not move at all. Not a
smaller gain, no gain. HQLS sat at 20.0% in every condition, LQHS and HQHS at
zero in every condition.

This reproduces what dbt Labs reported in 2026: a semantic layer scored 98 to
100% on the questions it modelled and 0% outside that scope. Same shape here, on
different data, with a 3B model on a laptop instead of a frontier model.

### 3. More accurate is not more useful

This is the part worth reading.

`v3` was written from the schema, the row contents and the declared foreign keys
alone. I did not look at the question list while writing it, so it cannot have
been tuned to the test. It covers four subject areas `v2` says nothing about. It
corrects three statements `v2` got wrong. I verified every factual claim in it
against the database before running it.

It scored 11.9% against `v2`'s 23.8%. On LQLS, 23.1% against 61.5%. One question
fixed, six broken.

Every sentence that caused a failure was true.

#### How a true statement broke four questions

`v3` says this, correctly, about policy money:

> Premium rows have `Amount_Type_Code = 'Year'`. Coverage limit rows have an
> empty `Amount_Type_Code`.

True of the `Policy_Amount` table. The model took it and applied it to a
different table:

```sql
-- v2, passes
SELECT T1.Company_Claim_Number, SUM(T2.Claim_Amount) AS Expense_Payment_Amount
FROM Claim AS T1
JOIN Claim_Amount AS T2 ON T1.Claim_Identifier = T2.Claim_Identifier
JOIN Expense_Payment AS T3 ON T2.Claim_Amount_Identifier = T3.Claim_Amount_Identifier
GROUP BY T1.Company_Claim_Number

-- v3, returns nothing
SELECT T1.Company_Claim_Number, T2.Claim_Amount
FROM Claim AS T1
JOIN Claim_Amount AS T2 ON T1.Claim_Identifier = T2.Claim_Identifier
WHERE T2.Amount_Type_Code = 'Expense Payment'
```

`Claim_Amount.Amount_Type_Code` is empty in this data. The query runs, raises
nothing, and returns no rows. All four claim-money questions failed this way.

Both documents warn that the column is empty. `v3` says it explicitly. The
warning lost to the analogy.

Measured across all 42 answers, queries touching `Amount_Type_Code` went from
4 under `v2` to 10 under `v3`.

Two more questions broke the same way for a different reason. `v3` documents
`Assesment_Party_Role`, a real table that records who performed an underwriting
assessment. Asked which agent sold each policy, the model abandoned
`Agreement_Party_Role` and joined through assessments instead, filtering for the
underwriter role. Documenting a real, similarly named table made the correct one
ambiguous.

See it yourself:

```bash
python 05_report.py --moved v2 v3
python 05_report.py --sql "expense payment amount"
```

The second prints the SQL every condition produced for one question, side by
side.

### 4. It was the additions, not the corrections

`v3` changed two kinds of thing at once: it added four subject areas, and it
corrected three statements `v2` had wrong. The aggregate score cannot say which
did the damage.

`v4` separates them. It is `v2` plus only the corrections, with none of the new
subject areas. 5.3 KB against `v2`'s 5.1 KB, two edits, 248 bytes.

```bash
python 05_report.py --moved v3 v4   # 5 fixed, 0 broken
python 05_report.py --moved v2 v4   # 1 fixed, 1 broken, net zero
```

Against `v3`: **five questions recovered, nothing broken.** All four
claim-money questions came back, and so did the agent question. So the five
losses were caused by the added subject areas, not by the corrections.

Against `v2`: net zero. One gained, one lost.

And the corrections turn out not to have earned their keep either. The question
`v4` gained, it gained by accident:

```sql
-- v4 "passes" "all the claims by claim number that were closed in 2019"
SELECT T1.Company_Claim_Number
FROM Claim AS T1
JOIN Claim_Amount AS T2 ON T1.Claim_Identifier = T2.Claim_Identifier
JOIN Loss_Payment AS T3 ON T2.Claim_Amount_Identifier = T3.Claim_Amount_Identifier
WHERE T1.Claim_Close_Date BETWEEN '2019-01-01' AND '2019-12-31'
```

Those joins have nothing to do with the question. It scores as correct because
both claims happen to have a loss payment, so the join removes no rows. `v3`
answered the same question with a genuinely correct query. `v4` got the right
answer for the wrong reason.

Meanwhile the question `v4` lost, it lost for no traceable reason at all. Its
query is structurally identical to `v2`'s correct one, same join, same filter.
It selected `Policy_Identifier` instead of `Policy_Number`. Nothing in the two
edits touches that choice.

So the honest summary of `v4` is: **the additions cost five questions, and the
corrections bought nothing measurable.** A 248 byte edit elsewhere in the
document flipped one unrelated answer in each direction.

### What this implies

A semantic layer is not a pile of true statements. Adding correct information
can reduce accuracy, because new facts compete with the facts the answer needs.

There is also a floor of instability. Temperature zero makes the model
deterministic, so the same prompt always gives the same SQL. It does not make
the model stable: the document is part of the prompt, so any edit anywhere in it
can flip any answer. At this model size that noise is worth roughly one question
in either direction per small edit, which is the same order as the gain from a
genuine correction. Changes smaller than a subject area cannot be evaluated on
42 questions.

It also reframes why `v2` did well. `v2` is narrow. Narrow was not a weakness, it
was the reason it worked. Scope discipline is not a shortcut to a semantic
layer, it is the thing that makes one function.

## Quick start

```bash
git clone https://github.com/BhargaviVudimudi/sql-semantic-benchmark
cd sql-semantic-benchmark
pip install -r requirements.txt

# the data and questions, Apache 2.0, not vendored here
git clone https://github.com/datadotworld/cwd-benchmark-data

python 01_load.py --data cwd-benchmark-data/ACME_Insurance/data
python 05_report.py
```

`05_report.py` reads the committed results, so the table above appears without
running anything against a model.

To reproduce a run you need [Ollama](https://ollama.com) and a model:

```bash
ollama pull qwen2.5-coder:3b

python 03_benchmark.py --context contexts/v2.md --runs bare,context \
    --out results/my-run.json
```

About 20 minutes for 42 questions on a laptop CPU. Temperature is zero, so the
same prompt gives the same SQL every time. Three identical floor test runs
confirmed this before any result was trusted.

A 7B model needs roughly 8 GB free and will not load on a 16 GB machine with a
browser open. That is why every number here is from a 3B model.

## What is in here

| | |
|---|---|
| `01_load.py` | builds `acme.duckdb`, one table per benchmark CSV |
| `02_extract_questions.py` | pulls the questions and reference answers out of the benchmark's Turtle file into `questions.json` |
| `03_benchmark.py` | the harness: prompts the model, runs the SQL, compares against the reference, classifies the failure |
| `04_floor_test.py` | one question under five conditions, to separate model capacity from document size and ordering effects |
| `05_report.py` | rebuilds every number in this README from `results/` |
| `contexts/` | the four context documents, the experimental variable |
| `results/` | raw output of every run: generated SQL, verdict, failure reason, timing |

## Method

**Scoring.** The generated SQL runs against DuckDB and its result set is
compared with the result of the reference SQL. Rows are sorted, floats rounded
to four places, so column order and row order do not matter but values do.
Failures are classified: wrong or invented column, wrong or invented table,
invalid SQL, returned nothing, wrong number of columns, missing rows, extra
rows, wrong values.

**42 of 44 questions.** Two are excluded because their *reference* SQL cannot
run in DuckDB, so there is no ground truth to score against. One uses BigQuery's
`DATE_DIFF(a, b, "day")`, the other contains MySQL style `#` comments. The
harness reports these as skipped rather than failed.

**Quadrants** come from the benchmark's own labels. The first two letters are
question complexity, the last two schema complexity, so HQLS is a hard question
against a simple part of the schema. Reporting them separately rather than as
one average is the whole reason the coverage effect is visible.

**Where the context documents came from.** `v1` and `v2` were written from the
DDL foreign keys, the CSV contents and the benchmark's OWL ontology. `v3` was
written from the loaded schema and row contents, with the question list
deliberately not consulted. No context document was written from the reference
SQL in `questions.json`, which holds the answers.

That said, `v1` and `v2` were iterated against LQLS failures, and diagnosing
those failures did involve reading reference SQL. So **`v2`'s LQLS figure is
optimistic** and should be read as a near ceiling rather than a typical result.
`v3`, written without question knowledge, is the clean measurement, and it is
the one that got worse.

## What this does not show

**One model, and a small one.** Everything here is `qwen2.5-coder:3b`. A larger
model may be less suggestible, and the interference in `v3` may shrink or vanish.
Until someone runs it, treat the mechanism as demonstrated and the magnitude as
unknown.

**Small numbers.** LQLS is 13 questions. 8 versus 3 is a real drop but a wide
interval. Nothing here supports a precise effect size.

**Execution accuracy is a weak measure on this data, and that is the biggest
problem here.** Most tables hold 2 to 8 rows. **39 of the 42 questions have a
correct answer of one or two rows, and 14 expect exactly one.** A wrong query
that returns a plausible row scores as correct.

This is not hypothetical. `v4` passes the 2019 question with two joins that have
nothing to do with it, purely because those joins happen to drop no rows. At
least one pass in the table above is luck rather than understanding, and there
may be more. Every figure here should be read with roughly a one question margin
in either direction, which is about 2.4 percentage points.

A stronger version of this work would use test suite accuracy, running each
query against several database states so an accidental match on one state is
caught. That is the standard fix and it is not implemented here.

**`v3` changed seven things at once**, so its score alone cannot attribute the
damage. Two things supply the attribution instead: the per question SQL, and
`v4`, which isolates the corrections from the additions and recovers five of the
six losses.

**Nothing here measures a commercial semantic layer.** A plain Markdown file
pasted into a prompt is the cheapest possible version of the idea. A real
semantic layer also constrains generation and validates queries before running
them, which this does not test.

## Background

- [A Benchmark to Understand the Role of Knowledge Graphs on Large Language
  Model's Accuracy for Question Answering on Enterprise SQL
  Databases](https://arxiv.org/abs/2311.07509) — the study this benchmark comes
  from, where accuracy went from about 17% on a raw schema to about 54% on an
  ontology backed version of the same data.
- [Increasing the LLM Accuracy for Question Answering: Ontologies to the
  Rescue](https://arxiv.org/abs/2405.11706) — the follow up, which validates the
  generated query against the ontology before running it.
- [Semantic Layer vs. Text-to-SQL: 2026 Benchmark
  Update](https://docs.getdbt.com/blog/semantic-layer-vs-text-to-sql-2026) —
  reports near perfect accuracy inside modelled scope and zero outside it. The
  coverage effect measured here is the same shape.
- [datadotworld/cwd-benchmark-data](https://github.com/datadotworld/cwd-benchmark-data)
  — the data, ontology, mappings and questions, Apache 2.0.

Most published work in this area is vendor produced and run on small question
sets, including this. Read the method before the headline figure, here as well
as there.

## Related

[pbi-ontology-gap](https://github.com/BhargaviVudimudi/pbi-ontology-gap) — reads
a Power BI semantic model and reports what it would still need to support an
ontology. The other half of the same question: this repository measures whether
written definitions help, that one finds out what your existing models are
missing.

## Licence

MIT, see `LICENSE`. The benchmark data is data.world's under Apache 2.0 and is
not included, see `NOTICE`.
