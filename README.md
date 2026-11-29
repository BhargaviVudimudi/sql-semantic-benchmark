# sql-semantic-benchmark

> ## Correction in progress, 29 November 2026
>
> **The `v3` and `owl` results below are not valid and are being re-measured.**
>
> The harness never pinned Ollama's context window, so it ran at the 4096 token
> default. The `v3` and `owl` prompts are both over 4,400 tokens, so the model
> was silently given a truncated document. Those two conditions did not measure
> what this README says they measured. Everything that depends on them is
> withdrawn until the reruns finish: the interference mechanism in Part C, the
> claim that an unmapped ontology is worse than nothing, and the `v4` isolation
> that was compared against `v3`.
>
> Re-running the same questions with the window pinned changes 11 of 13 answers,
> so the effect is large.
>
> **A second problem found at the same time.** Even with settings matched, two
> runs of the same 13 questions differ on two of them, one cosmetically and one
> substantively. Temperature zero does not give bit-identical output here. So
> this benchmark has a noise floor of roughly one question in thirteen, and any
> result smaller than that, including `v4`'s net-zero movement, is noise rather
> than an effect.
>
> **What is unaffected**, because those prompts are well under 4096 tokens: the
> `bare`, `keys`, `v1`, `v2` and `v4` runs. So Part A section 1, Part A section
> 3 and Part B still stand, and the gain from 7.7% to 61.5% is far outside the
> noise floor.
>
> The harness now takes `--num-ctx` and prints the prompt size and a warning at
> the start of every run. This section will be removed and the numbers corrected
> once the reruns are done.


**Does explaining your data to an AI actually make it better at querying your
data? Measured six ways, on a public benchmark, with the raw results included.**

It depends entirely on what you give it.

- Declared primary and foreign keys: **no effect at all.**
- The benchmark's own OWL ontology: **worse than giving it nothing.**
- A 5 KB plain English note mapping business words to actual columns: **eight
  times better.**
- A longer, more complete, more factually correct version of that note: **half
  as good.**

Every number here is produced by `05_report.py` from the raw files in
`results/`. Nothing is typed by hand.

---

## The short version

If you have ever handed a new person a database and watched them query the
wrong column, you already understand this project.

Give an AI a database and ask a question in plain English. It has to write the
SQL. On its own it got **3 of 42 questions right**.

I then tried three different ways of helping it.

**Giving it the foreign keys did nothing.** Not a small gain. Zero, in every
category. It wrote different SQL, so it clearly read them, and it was wrong in
exactly the same places.

**Giving it the formal ontology made things worse.** The ontology describes
concepts like Agent and PolicyHolder. There are no such tables. The model spent
its answers querying things that do not exist, and scored below the baseline.

**Giving it a short note in plain English worked.** Things like "the thing
people call the claim number lives in this column, not that one." That took it
from 1 out of 13 to 8 out of 13 on the questions the note covered.

Then I made the note longer and added more correct information, and it dropped
back again.

So the useful thing was never structure, and never formality. It was **the
mapping between the words people say and the columns that hold the answer.**

## The problem, in plain terms

A database column is just a name and a type. `Company_Claim_Number` and
`Claim_Identifier` are both numbers identifying a claim. Nothing in the database
says which one a person means by "claim number." One is the reference printed on
correspondence, the other an internal row number.

So when someone asks "show me the loss payment for each claim, by claim number",
the AI guesses. And a guess that runs without an error is worse than one that
crashes, because nobody notices.

The proposed fix has many names: semantic layer, ontology, knowledge graph,
metrics layer, data dictionary. They share one idea: **write down what the data
means, somewhere a machine can read it.**

That sounds obviously true, and it is mostly claimed by companies selling
semantic layers, on benchmarks they designed. So it is worth checking, and worth
checking which *kind* of writing it down actually pays.

## How it works

![How the benchmark is wired: the benchmark data is loaded into DuckDB and the questions extracted, then seven conditions differing only in what the model is told are run through the harness, which prompts the model, runs the SQL, compares it with the reference result and classifies the failure](docs/architecture.png)

Only one thing changes between conditions: what the model is told. The model,
the database, the questions, the prompt wrapper and the temperature are the
same in all seven.

## Result

```
Accuracy by quadrant
  code  what it means                               n           bare         keys           v1           v2           v3           v4          owl
  LQLS  simple question, simple part of the schema 13    1/13   7.7%  1/13   7.7%  5/13  38.5%  8/13  61.5%  3/13  23.1%  8/13  61.5%  0/13   0.0%
  HQLS  hard question, simple part of the schema   10    2/10  20.0%  2/10  20.0%            -  2/10  20.0%  2/10  20.0%  2/10  20.0%  2/10  20.0%
  LQHS  simple question, hard part of the schema    9     0/9   0.0%   0/9   0.0%            -   0/9   0.0%   0/9   0.0%   0/9   0.0%   0/9   0.0%
  HQHS  hard question, hard part of the schema     10    0/10   0.0%  0/10   0.0%            -  0/10   0.0%  0/10   0.0%  0/10   0.0%  0/10   0.0%
  ALL   every question                             42    3/42   7.1%  3/42   7.1%  5/13  38.5% 10/42  23.8%  5/42  11.9% 10/42  23.8%  2/42   4.8%
```

The benchmark sorts its own questions four ways, by how hard the question is and
how hard the part of the schema is. Keeping those separate instead of averaging
them is the only reason the most important effect here is visible.

| | what the model was given | size |
|---|---|---|
| `bare` | table and column names and types | |
| `keys` | the same, plus the primary and foreign keys the source DDL declares | +2.1 KB |
| `v1` | bare schema plus a first attempt at a plain English note | 3.7 KB |
| `v2` | `v1` plus a list of columns that do not exist | 5.1 KB |
| `v3` | four new subject areas and three corrections, written without seeing the questions | 12.3 KB |
| `v4` | `v2` plus only `v3`'s corrections, none of its additions | 5.3 KB |
| `owl` | bare schema plus the benchmark's own OWL ontology | 12.9 KB |

Same model (`qwen2.5-coder:3b`), same database, same questions, temperature zero
throughout. `v1` was only run on the 13 simplest questions, so its ALL figure is
not comparable with the rest.

---

# Part A: what helps, and what does not

## 1. Foreign keys did nothing

The baseline shows the model table and column names with types, and no
constraints, because the tables are built from CSVs. The obvious objection is
that this is an unfairly weak baseline, since any real schema dump carries the
keys. So I tested it.

`keys` adds 2,120 characters: 13 primary keys and 17 foreign keys, exactly as
the benchmark's DDL declares them.

**Zero fixed. Zero broken. Identical in all four categories.**

This is not the model ignoring the text. **35 of the 42 generated queries came
out different.** It read the keys, wrote different SQL because of them, and was
wrong in the same places.

Worth noting what it was handed for free and still could not use:

```
Policy(Policy_Identifier) -> Agreement(Agreement_Identifier)
```

That is the "a policy is an agreement" fact that `v2` spends a paragraph
establishing in prose, and it is one of the facts that earned `v2` its gain.
Declared as a constraint it was worth nothing. Written as a sentence it was
worth questions.

**The model's problem was never that it did not know how the tables connect. It
was that it did not know what the words meant.**

## 2. The formal ontology was worse than nothing

The benchmark ships `ontology/insurance.ttl`, an OWL ontology of the insurance
domain. The research this benchmark comes from used it to get from about 17% to
about 54%. So the obvious thing is to paste it in.

It scored **4.8%, below the 7.1% baseline.** On the simple questions, **0.0%**,
where the plain English note got 61.5%. It broke 8 questions that `v2` answered
correctly and fixed none.

The failure mode says why. `wrong or invented table` happened 16 times, against
6 at baseline.

The ontology declares 11 classes. The model used **seven of them as table
names**:

```
Agent  PolicyHolder  LossPayment  LossReserve  ExpensePayment
ExpenseReserve  PolicyCoverageDetail
```

None of those are tables. `Loss_Payment` exists with an underscore. `Agent` and
`PolicyHolder` are not tables in any spelling: they are role codes `AG` and `PH`
in a `Party_Role` lookup.

The reason is simple once you look. **The ontology mentions zero physical column
names.** It is a pure concept layer. The bridge from concept to table is the
R2RML mapping file, which the benchmark also ships and which I deliberately did
not include, because I wanted to know what the ontology alone is worth.

The answer is that it is worth less than nothing. It hands the model a confident
vocabulary that corresponds to nothing queryable, and the model spends its
answers on tables that do not exist.

This is not a criticism of the original research. They queried the knowledge
graph through the mappings, which is a different setup. It is a warning about a
specific and very common mistake: **having an ontology does not help text-to-SQL
unless something connects it to the physical schema.** An unmapped ontology is
not a head start. It is a liability.

## 3. What actually worked was a mapping, written in English

`v2` is 5 KB of sentences like this:

> "claim number" is `Claim.Company_Claim_Number`. It is never
> `Claim_Identifier` and there is no column called `Claim_Number`.

That is a mapping from a business word to a physical column. It is the same job
R2RML does, written in prose. It is the only one of the three approaches that
moved the number, and it moved it eight times.

**Naming the wrong answer is what did the work, not defining the right one.**

`v1` already said:

> "claim number" is `Claim.Company_Claim_Number`, not `Claim_Identifier`.

A correct definition, one wrong option ruled out. The model then invented
`Claim_Number`, a name `v1` never mentioned, and failed four questions on it.

`v2` changed three things: it added "and there is no column called
`Claim_Number`", it listed that column in a section titled "Columns that do not
exist", and it repeated the rule a third time inside the section where it is
needed. All four passed. That is the entire 38.5% to 61.5% step.

If you write one of these documents, write down what people get wrong, not just
what is true, and repeat it where it is needed rather than once at the top.

---

# Part B: how far it reaches

## 4. Only as far as its coverage, and not one question further

The three categories the note does not address did not move at all, under any
condition. The "hard question, simple schema" group sat at 20.0% in every single
run. Both "hard schema" groups sat at zero in every single run.

This matches what dbt Labs reported in 2026: their semantic layer scored 98 to
100% on questions it modelled and 0% outside that scope.

A semantic layer is not a general improvement to your data. It is a precise
improvement to the specific things it describes.

---

# Part C: what breaks it

## 5. More accurate is not more useful

`v3` was written from the schema, the row contents and the declared foreign
keys. I deliberately did not look at the question list, so it cannot have been
tuned to the test. It covers four subject areas `v2` says nothing about, and
corrects three statements `v2` got wrong. I verified every factual claim in it
against the database before running it.

It scored 11.9% against `v2`'s 23.8%. On the simple questions, 23.1% against
61.5%. One question fixed, six broken.

**Every sentence that caused a failure was true.**

### How a true statement broke four questions

`v3` says this, correctly, about policy money:

> Premium rows have `Amount_Type_Code = 'Year'`. Coverage limit rows have an
> empty `Amount_Type_Code`.

True of the `Policy_Amount` table. The model applied it to a different one:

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
error, returns zero rows.

Both documents warn that the column is empty. `v3` says it explicitly. **The
warning lost to the analogy.** Across all 42 answers, queries touching
`Amount_Type_Code` went from 4 under `v2` to 10 under `v3`.

Two more broke for a related reason. `v3` documents `Assesment_Party_Role`, a
real table recording who performed an underwriting assessment. Asked which agent
sold each policy, the model abandoned the correct `Agreement_Party_Role` and
joined through assessments instead. Documenting a real, similarly named table
made the correct one ambiguous.

See any of this yourself:

```bash
python 05_report.py --moved v2 v3
python 05_report.py --sql "expense payment amount"
```

The second prints the SQL every version produced for one question, side by side.
It is the most convincing thing here.

## 6. It was the additions, not the corrections

`v3` changed two kinds of thing at once, so its score cannot say which did the
damage. `v4` separates them: `v2` plus only the corrections, none of the new
subject areas. Two edits, 248 bytes.

```bash
python 05_report.py --moved v3 v4   # 5 fixed, 0 broken
python 05_report.py --moved v2 v4   # 1 fixed, 1 broken, net zero
```

Against `v3`: **five recovered, nothing broken.** The losses came from the added
subject areas, not the corrections.

Against `v2`: net zero, and neither movement is real. The gain was luck:

```sql
-- v4 "passes" "all the claims by claim number closed in 2019"
SELECT T1.Company_Claim_Number
FROM Claim AS T1
JOIN Claim_Amount AS T2 ON T1.Claim_Identifier = T2.Claim_Identifier
JOIN Loss_Payment AS T3 ON T2.Claim_Amount_Identifier = T3.Claim_Amount_Identifier
WHERE T1.Claim_Close_Date BETWEEN '2019-01-01' AND '2019-12-31'
```

Those joins are irrelevant to the question. It scores correct only because both
claims happen to have a loss payment, so the joins drop no rows.

The loss has no traceable cause. `v4`'s query is structurally identical to
`v2`'s correct one, same join, same filter, but it selected `Policy_Identifier`
instead of `Policy_Number`. Nothing in the two edits touches that.

**So the additions cost five questions and the corrections bought nothing
measurable.**

---

## What all this implies

**Write mappings, not models.** The thing that paid was connecting business
vocabulary to physical columns. Structure did not pay. Formal concept modelling,
without that connection, cost more than it gave.

**An ontology without its mapping is a liability.** If you have an OWL file and
no R2RML or equivalent, and you are pointing an LLM at SQL, you are handing it
confident names for things it cannot query.

**A semantic layer is not a pile of true statements.** Adding correct
information reduced accuracy, because new facts compete with the facts the
answer needs. Restraint matters as much as coverage.

**There is a floor of instability.** Temperature zero makes the model
deterministic, not stable. The document is part of the prompt, so an edit
anywhere can flip an answer the edit has nothing to do with. Here that runs to
about one question per small edit, the same size as a real correction's gain.
**Changes smaller than a subject area cannot be evaluated on 42 questions.**

**Narrow was not a weakness.** `v2` is the narrowest document that says anything
useful, and it is the best performer. Scope discipline is what makes one of
these function.

---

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

That reads the committed results, so the table above appears without running
anything against a model.

To run it yourself you need [Ollama](https://ollama.com):

```bash
ollama pull qwen2.5-coder:3b

# the plain English note
python 03_benchmark.py --context contexts/v2.md --runs bare,context \
    --out results/my-run.json

# the schema with its declared keys
python 03_benchmark.py --schema keys --runs bare --out results/my-keys.json

# the ontology
python 03_benchmark.py --runs context \
    --context cwd-benchmark-data/ACME_Insurance/ontology/insurance.ttl \
    --out results/my-owl.json
```

About 20 minutes per 42 questions on a laptop CPU.

A 7B model needs roughly 8 GB free and will not load on a 16 GB machine with a
browser open. That is why every number here comes from a 3B model.

## What is in here

| | |
|---|---|
| `01_load.py` | builds `acme.duckdb`, one table per benchmark CSV |
| `02_extract_questions.py` | pulls questions and reference answers out of the benchmark's Turtle file into `questions.json` |
| `03_benchmark.py` | the harness: prompts the model, runs the SQL, compares against the reference, classifies the failure |
| `04_floor_test.py` | one question under five conditions, to separate model capacity from document size and ordering effects |
| `05_report.py` | rebuilds every number in this README from `results/` |
| `contexts/` | the four plain English documents, the experimental variable |
| `results/` | raw output of every run: generated SQL, verdict, failure reason, timing |

If you open one thing, open `contexts/v2.md`. It is the 5 KB that produced the
8x, and it reads in three minutes.

## Method

**The prompt.** This is the whole experiment, so here it is:

```
You are writing SQL for a DuckDB database.

Schema:
{schema}

Notes on what the data means:        <- only in the document conditions
{context}

Question: {question}

Reply with a single SQL query and nothing else. No explanation, no markdown.
```

**The schema** is generated from the live database, one line per table:
`Claim(Claim_Identifier BIGINT, Company_Claim_Number BIGINT, ...)`. Names and
types only, no constraints, because DuckDB has none after a CSV load. The `keys`
condition appends the DDL's declared primary and foreign keys to that, and
nothing else.

**Scoring.** The generated SQL runs against DuckDB and its result is compared
with the result of the benchmark's own reference SQL. Same rows and same values
means correct. Row and column order do not matter. Failures are classified by
reason, and that breakdown proved more useful than the score.

**42 of 44 questions.** Two are excluded because their *reference* SQL cannot run
in DuckDB, so there is no ground truth. One uses BigQuery's
`DATE_DIFF(a, b, "day")`, the other has MySQL style `#` comments.

**Determinism** was checked with three identical runs of `04_floor_test.py`,
which is one question under five conditions, not the full 42. Identical output
each time.

**Where the documents came from.** `v1` and `v2` were written from the DDL
foreign keys, the CSV contents and the benchmark's OWL ontology. `v3` was written
from the loaded schema and row contents with the question list deliberately not
consulted. No document was written from the reference SQL in `questions.json`,
which holds the answers.

That said, `v1` and `v2` were iterated against failures on the simple questions,
and diagnosing those failures did involve reading reference SQL. So **`v2`'s
61.5% is optimistic** and should be read as near a ceiling. `v3`, written without
question knowledge, is the clean measurement, and it is the one that got worse.

## What this does not show

Being clear about this matters more than the numbers.

**The effective sample is query patterns, not questions.** This is the most
important caveat here. `v2`'s 8 passes on the simple questions are **three
distinct query shapes**: a marker-table join counted four times, a role join
counted twice, and a plain single-table select counted twice. The six `v3`
regressions are **two shapes**. So "eight passes" and "six regressions" are far
less independent than they look, and no statistical claim should be built on
them. The direction of the effects is large and consistent; their precision is
not established.

**One model, and a small one.** Everything is `qwen2.5-coder:3b`. A larger model
may be less suggestible, and the `v3` interference may shrink or vanish. Treat
the mechanisms as demonstrated and the magnitudes as unknown.

**The scoring is weak on data this small.** Most tables hold 2 to 8 rows. **39 of
the 42 questions have a correct answer of one or two rows, and 14 expect exactly
one.** A wrong query returning a plausible row scores as correct, and `v4`'s 2019
question is a demonstrated case. Read every figure with about a one question
margin, 2.4 percentage points. The standard fix is test suite accuracy, running
each query against several database states. Not implemented here.

**The ontology was tested without its mappings, on purpose.** The benchmark ships
an R2RML file that bridges ontology to schema, and I did not include it. So the
`owl` result shows what an unmapped ontology does, not what the original research
measured. Testing ontology plus mappings is the obvious next run.

**Nothing here measures a commercial semantic layer.** A file pasted into a
prompt is the cheapest possible version of the idea. A real semantic layer also
constrains how the query is generated and validates it before running, neither of
which is tested.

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
  reports near perfect accuracy inside modelled scope and zero outside it.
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
written definitions help and which kind. That one asks what your existing models
are already missing.

## Licence

MIT, see `LICENSE`. The benchmark data belongs to data.world under Apache 2.0,
is not included here, and its licence is in `LICENSE-Apache-2.0.txt`. See
`NOTICE`.
