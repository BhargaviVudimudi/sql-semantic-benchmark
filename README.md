# sql-semantic-benchmark

**Does explaining your data to an AI actually make it better at querying your
data? Measured, on a public benchmark, with the raw results included.**

Yes, by about eight times. But only for the parts you explained. And when I
wrote a longer, more complete, more factually correct explanation, it got
*worse*, by half.

Every number here is produced by `05_report.py` from the raw files in
`results/`. Nothing is typed by hand.

---

## The short version

If you have ever handed a new person a database and watched them write a query
against the wrong column, you already understand this project.

Give an AI a database and ask it a question in plain English. It has to turn
that into SQL. On its own it got **3 of 42 questions right**.

Then I wrote a short note explaining what the data means. Things like "the thing
people call the claim number is in this column, not that one." Asked the same 42
questions again: **10 right**, and on the specific topics the note covered, it
went from 1 out of 13 to 8 out of 13.

Then I made the note longer and added more correct information. It dropped back
to **5 out of 42**.

That last result is the interesting one, and most of this README is about why it
happened.

The short answer is that a new person given twenty pages gets confused and
starts applying a rule from page 3 to a situation on page 17. The AI did exactly
that, and I can show you the line of SQL where it happened.

## The problem, in plain terms

A database column is just a name and a type. `Company_Claim_Number` and
`Claim_Identifier` are both numbers that identify a claim. Nothing in the
database says which one a human means when they say "claim number." One is the
reference printed on correspondence, the other is an internal row number.

So when someone asks an AI "show me the loss payment for each claim, by claim
number", the AI has to guess. And a guess that runs without an error is worse
than one that crashes, because nobody notices.

The proposed fix has several names: a semantic layer, an ontology, a knowledge
graph, a metrics layer, a data dictionary. Underneath the labels they share one
idea: **write down what the data means, somewhere a machine can read it.** Then
the AI does not have to guess.

That sounds obviously true. It is also mostly claimed by companies selling
semantic layers, on benchmarks they designed. So it is worth checking.

This repository checks it the cheapest possible way. The "semantic layer" here
is a plain Markdown file pasted into the prompt. If the idea works at all, it
should show up even in that form.

## What I did

- **The database.** A small property and casualty insurance schema, 29 tables,
  published by data.world as a text-to-SQL benchmark. Loaded into DuckDB, which
  needs no server.
- **The questions.** 42 real business questions that came with the benchmark,
  each with a reference answer written by its authors. Things like "return all
  the policies and the agents that sold them."
- **The AI.** `qwen2.5-coder:3b`, running locally through Ollama on a laptop.
  Small and free, so anyone can repeat this.
- **The variable.** Four versions of a written explanation of the data, from
  3.7 KB to 12.3 KB. These are in `contexts/`.
- **The control.** Temperature zero, so the model is deterministic. The same
  prompt always produces the same SQL. I confirmed this with three identical
  runs before trusting any result.

**How scoring works.** The AI's SQL is run against the database, and its result
is compared with the result of the benchmark's own reference SQL. Same rows and
same values means correct. Row order and column order do not matter. When it is
wrong, the harness also records *why*: invented a column, invented a table,
invalid SQL, returned nothing, and so on. That breakdown turned out to be more
useful than the score.

## Result

```
Accuracy by quadrant
  code  what it means                               n           bare           v1           v2           v3           v4
  LQLS  simple question, simple part of the schema 13    1/13   7.7%  5/13  38.5%  8/13  61.5%  3/13  23.1%  8/13  61.5%
  HQLS  hard question, simple part of the schema   10    2/10  20.0%            -  2/10  20.0%  2/10  20.0%  2/10  20.0%
  LQHS  simple question, hard part of the schema    9     0/9   0.0%            -   0/9   0.0%   0/9   0.0%   0/9   0.0%
  HQHS  hard question, hard part of the schema     10    0/10   0.0%            -  0/10   0.0%  0/10   0.0%  0/10   0.0%
  ALL   every question                             42    3/42   7.1%  5/13  38.5% 10/42  23.8%  5/42  11.9% 10/42  23.8%
```

The benchmark sorts its own questions into four groups by how hard the question
is and how hard the part of the schema is. Keeping them separate rather than
averaging them is the only reason the most important effect here is visible at
all.

`bare` is the schema alone, no explanation. The rest add a document:

| | size | what it is |
|---|---|---|
| `v1` | 3.7 KB | first attempt |
| `v2` | 5.1 KB | `v1` plus a list of columns that do not exist |
| `v3` | 12.3 KB | four new subject areas, three corrections, written without seeing the questions |
| `v4` | 5.3 KB | `v2` plus only `v3`'s corrections, none of its additions |

`v1` was only run on the 13 simplest questions, so its ALL figure is not
comparable with the rest.

Four things come out of this.

### 1. Writing the definitions down works

On the questions the document covers, 7.7% to 61.5%. Eight times the baseline,
from a 5 KB text file, with the model and the database held constant.

Nothing in the document is clever. It is mostly sentences like this:

> "claim number" is `Claim.Company_Claim_Number`. It is never
> `Claim_Identifier` and there is no column called `Claim_Number`.

**Naming the wrong answer is what worked, not defining the right one.** This is
worth dwelling on, because it is not what you would guess.

`v1` already said:

> "claim number" is `Claim.Company_Claim_Number`, not `Claim_Identifier`.

A correct definition, and one wrong option ruled out. The model then invented
`Claim_Number`, a column name that does not exist and that `v1` had never
mentioned. It failed all four claim-money questions on it.

`v2` changed three things. It added "and there is no column called
`Claim_Number`" to that line. It listed `Claim.Claim_Number` in a new section
titled "Columns that do not exist". And it repeated the rule a third time inside
the section about claim amounts, where it is actually needed.

All four questions passed. That is the entire 38.5% to 61.5% step.

So: ruling out the specific wrong answer by name, and repeating the rule at the
point of use, beat stating the right answer once. If you write one of these
documents, write down what people get wrong, not just what is true.

`v2` also broke one question `v1` had right. Even the version that improved
things regressed something. Hold on to that before reading section 3.

### 2. It works only as far as its coverage reaches

The three groups of questions the document does not address did not move at all.
Not a smaller gain. No gain. The "hard question, simple schema" group sat at
20.0% in every single condition, and both "hard schema" groups sat at zero in
every single condition.

This matches what dbt Labs reported in 2026: their semantic layer scored 98 to
100% on the questions it modelled and 0% on everything outside that scope. Same
shape here, on different data, with a 3B model on a laptop instead of a frontier
model.

The practical reading: a semantic layer is not a general improvement to your
data. It is a precise improvement to the specific things it describes, and it
does nothing one question beyond them.

### 3. More accurate is not more useful

This is the part worth reading.

`v3` was written from the schema, the actual row contents and the declared
foreign keys. I deliberately did not look at the question list while writing it,
so it cannot have been tuned to the test. It covers four subject areas `v2` says
nothing about. It corrects three statements `v2` got wrong. I verified every
factual claim in it against the database before running it.

It scored 11.9% against `v2`'s 23.8%. On the simple questions, 23.1% against
61.5%. One question fixed, six broken.

**Every sentence that caused a failure was true.**

#### How a true statement broke four questions

`v3` says this, correctly, about policy money:

> Premium rows have `Amount_Type_Code = 'Year'`. Coverage limit rows have an
> empty `Amount_Type_Code`.

True of the `Policy_Amount` table. The model took the idea and applied it to a
completely different table:

```sql
-- v2, correct
SELECT T1.Company_Claim_Number, SUM(T2.Claim_Amount) AS Expense_Payment_Amount
FROM Claim AS T1
JOIN Claim_Amount AS T2 ON T1.Claim_Identifier = T2.Claim_Identifier
JOIN Expense_Payment AS T3 ON T2.Claim_Amount_Identifier = T3.Claim_Amount_Identifier
GROUP BY T1.Company_Claim_Number

-- v3, returns nothing at all
SELECT T1.Company_Claim_Number, T2.Claim_Amount
FROM Claim AS T1
JOIN Claim_Amount AS T2 ON T1.Claim_Identifier = T2.Claim_Identifier
WHERE T2.Amount_Type_Code = 'Expense Payment'
```

`Claim_Amount.Amount_Type_Code` is empty in this data. The query runs, raises no
error, and returns zero rows. All four claim-money questions failed this way.

Both documents warn that this column is empty. `v3` says so explicitly. **The
warning lost to the analogy.**

Counted across all 42 answers, queries touching `Amount_Type_Code` went from 4
under `v2` to 10 under `v3`.

Two more questions broke the same way for a different reason. `v3` documents
`Assesment_Party_Role`, a real table recording who performed an underwriting
assessment. Asked which agent sold each policy, the model abandoned the correct
`Agreement_Party_Role` and joined through assessments instead, filtering for the
underwriter role. Documenting a real, similarly named table made the correct one
ambiguous.

See any of this yourself:

```bash
python 05_report.py --moved v2 v3
python 05_report.py --sql "expense payment amount"
```

The second prints the SQL every version produced for one question, side by side.
It is the most convincing thing in the repository.

### 4. It was the additions, not the corrections

`v3` changed two kinds of thing at once. It added four subject areas, and it
corrected three statements `v2` had wrong. A score cannot tell you which of
those did the damage.

`v4` separates them. It is `v2` plus only the corrections, with none of the new
subject areas. 5.3 KB against `v2`'s 5.1 KB: two edits, 248 bytes.

```bash
python 05_report.py --moved v3 v4   # 5 fixed, 0 broken
python 05_report.py --moved v2 v4   # 1 fixed, 1 broken, net zero
```

Against `v3`: **five questions recovered, nothing broken.** All four claim-money
questions came back, and so did the agent question. So the losses were caused by
the added subject areas, not by the corrections.

Against `v2`: net zero. One gained, one lost. And neither is real.

The gain was luck:

```sql
-- v4 "passes" "all the claims by claim number that were closed in 2019"
SELECT T1.Company_Claim_Number
FROM Claim AS T1
JOIN Claim_Amount AS T2 ON T1.Claim_Identifier = T2.Claim_Identifier
JOIN Loss_Payment AS T3 ON T2.Claim_Amount_Identifier = T3.Claim_Amount_Identifier
WHERE T1.Claim_Close_Date BETWEEN '2019-01-01' AND '2019-12-31'
```

Those two joins have nothing to do with the question. It scores as correct only
because both claims happen to have a loss payment, so the joins remove no rows.
`v3` answered that same question with a genuinely correct query. `v4` got the
right answer for the wrong reason.

The loss has no traceable cause at all. `v4`'s query is structurally identical
to `v2`'s correct one, same join, same filter. It selected `Policy_Identifier`
instead of `Policy_Number`. Nothing in the two edits touches that choice.

So the honest summary of `v4` is: **the additions cost five questions, and the
corrections bought nothing measurable.**

### What all this implies

**A semantic layer is not a pile of true statements.** Adding correct
information can reduce accuracy, because new facts compete with the facts the
answer actually needs. Coverage is not the only thing that matters. Restraint
matters too.

**There is a floor of instability.** Temperature zero makes the model
deterministic, so the same prompt always gives the same SQL. It does not make
the model *stable*. The document is part of the prompt, so an edit anywhere in
it can flip any answer, including answers to questions the edit has nothing to
do with. At this model size that noise runs to roughly one question in either
direction per small edit, which is the same size as the gain a real correction
would give. **Changes smaller than a subject area cannot be evaluated on 42
questions.**

**It reframes why `v2` did well.** `v2` is narrow. Narrow was not a weakness, it
was the reason it worked. Scope discipline is not a shortcut to a semantic
layer. It is the thing that makes one function.

## Reproduce it

```bash
git clone https://github.com/BhargaviVudimudi/sql-semantic-benchmark
cd sql-semantic-benchmark
pip install -r requirements.txt

# the data and questions, Apache 2.0, not copied into this repo
git clone https://github.com/datadotworld/cwd-benchmark-data

python 01_load.py --data cwd-benchmark-data/ACME_Insurance/data
python 05_report.py
```

That reads the committed results, so you get the table above without running
anything against a model.

To run the benchmark yourself you need [Ollama](https://ollama.com):

```bash
ollama pull qwen2.5-coder:3b

python 03_benchmark.py --context contexts/v2.md --runs bare,context \
    --out results/my-run.json
```

About 20 minutes for 42 questions on a laptop CPU.

A 7B model needs roughly 8 GB free and will not load on a 16 GB machine with a
browser open. That is why every number here comes from a 3B model.

## What is in here

| | |
|---|---|
| `01_load.py` | builds `acme.duckdb`, one table per benchmark CSV |
| `02_extract_questions.py` | pulls the questions and reference answers out of the benchmark's Turtle file into `questions.json` |
| `03_benchmark.py` | the harness: prompts the model, runs the SQL, compares against the reference, classifies the failure |
| `04_floor_test.py` | one question under five conditions, to separate model capacity from document size and ordering effects |
| `05_report.py` | rebuilds every number in this README from `results/` |
| `contexts/` | the four documents, the experimental variable |
| `results/` | raw output of every run: generated SQL, verdict, failure reason, timing |

If you only open one thing, open `contexts/v2.md`. It is the 5 KB that produced
the 8x gain, and it is short enough to read in three minutes.

## Method

**42 of 44 questions.** Two are excluded because their *reference* SQL cannot run
in DuckDB, so there is no ground truth to compare against. One uses BigQuery's
`DATE_DIFF(a, b, "day")`, the other contains MySQL style `#` comments. The
harness reports these as skipped, not failed.

**Where the documents came from.** `v1` and `v2` were written from the DDL
foreign keys, the CSV contents and the benchmark's OWL ontology. `v3` was written
from the loaded schema and row contents, with the question list deliberately not
consulted. No document was written from the reference SQL in `questions.json`,
which contains the answers.

That said, `v1` and `v2` were iterated against failures on the simple questions,
and diagnosing those failures did involve reading reference SQL. So **`v2`'s
61.5% is optimistic** and should be read as close to a ceiling rather than a
typical result. `v3`, written without any question knowledge, is the clean
measurement, and it is the one that got worse.

## What this does not show

Being clear about this matters more than the numbers.

**One model, and a small one.** Everything here is `qwen2.5-coder:3b`. A larger
model may be less suggestible and the interference in `v3` may shrink or vanish.
Until someone runs it, treat the mechanism as demonstrated and the size of the
effect as unknown.

**Small numbers.** The simple-question group is 13 questions. 8 versus 3 is a
real drop but a wide interval. Nothing here supports a precise effect size.

**The scoring is weak on data this small, and this is the biggest problem.**
Most tables hold 2 to 8 rows. **39 of the 42 questions have a correct answer of
one or two rows, and 14 expect exactly one.** A wrong query that returns a
plausible row scores as correct.

That is not hypothetical. `v4` passes the 2019 question with two irrelevant
joins, purely because those joins happen to drop no rows. At least one pass in
the table above is luck rather than understanding, and there may be more. Read
every figure with about a one question margin, which is 2.4 percentage points.
The standard fix is test suite accuracy, running each query against several
database states so an accidental match on one state gets caught. It is not
implemented here.

**`v3` changed seven things at once**, so its score alone cannot attribute the
damage. Two things supply the attribution instead: the per question SQL, and
`v4`, which isolates the corrections from the additions and recovers five of the
six losses.

**Nothing here measures a commercial semantic layer.** A Markdown file pasted
into a prompt is the cheapest possible version of the idea. A real semantic layer
also constrains how the query is generated and validates it before running it,
neither of which is tested.

## Background

- [A Benchmark to Understand the Role of Knowledge Graphs on Large Language
  Model's Accuracy for Question Answering on Enterprise SQL
  Databases](https://arxiv.org/abs/2311.07509). The study this benchmark comes
  from, where accuracy went from about 17% on a raw schema to about 54% on an
  ontology backed version of the same data.
- [Increasing the LLM Accuracy for Question Answering: Ontologies to the
  Rescue](https://arxiv.org/abs/2405.11706). The follow up, which validates the
  generated query against the ontology before running it.
- [Semantic Layer vs. Text-to-SQL: 2026 Benchmark
  Update](https://docs.getdbt.com/blog/semantic-layer-vs-text-to-sql-2026). It
  reports near perfect accuracy inside modelled scope and zero outside it. The
  coverage effect in section 2 is the same shape.
- [datadotworld/cwd-benchmark-data](https://github.com/datadotworld/cwd-benchmark-data)
  holds the data, ontology, mappings and questions, Apache 2.0.

Most published work in this area is vendor produced and run on small question
sets, including this. Read the method before the headline figure, here as much
as anywhere else.

## Related

[pbi-ontology-gap](https://github.com/BhargaviVudimudi/pbi-ontology-gap) reads a
Power BI semantic model and reports what it would still need to support an
ontology.

The two repositories are halves of the same question. This one asks whether
written definitions help and by how much. That one asks what your existing
models are already missing.

## Licence

MIT, see `LICENSE`. The benchmark data belongs to data.world under Apache 2.0
and is not included here, see `NOTICE`.
