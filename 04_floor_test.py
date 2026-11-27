"""
Step 4: why did the context document not help?

"Context made no difference" has three possible causes and the main benchmark
cannot tell them apart:

  1. the model is too small to use a written document at all
  2. the document is drowned by a 29 table schema dump
  3. the document is badly written

This runs one question under five conditions, changing one thing at a time,
to find out which. It takes about a minute.

    python 04_floor_test.py --model qwen2.5-coder:3b

The question is the clearest case in the benchmark. Asked for claims by claim
number, the model writes `ClaimNumber`. The column is `Company_Claim_Number`.
Nothing else about the query is wrong, so one fact decides it, and we can check
directly whether the model used that fact.
"""

import argparse
import importlib.util
import json
import re

import duckdb

spec = importlib.util.spec_from_file_location("harness", "03_benchmark.py")
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

QUESTION = "Return all the claims we have by claim number, open date and close date?"
THE_FACT = "company_claim_number"

ONE_RULE = (
    'The business term "claim number" means the column Company_Claim_Number '
    "in the Claim table. It does not mean Claim_Identifier."
)


def tiny_schema(con):
    """Only the table this question needs."""
    cols = con.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_name='Claim' ORDER BY ordinal_position").fetchall()
    return "Claim(" + ", ".join(f"{c} {d}" for c, d in cols) + ")"


def prompt_for(question, schema, context, context_first):
    head = ["You are writing SQL for a DuckDB database."]
    sch = ["Schema:", schema]
    ctx = (["Notes on what the data means:", context] if context else [])
    body = (ctx + [""] + sch) if context_first else (sch + [""] + ctx)
    tail = ["", f"Question: {question}", "",
            "Reply with a single SQL query and nothing else. No explanation, no markdown."]
    return "\n".join(head + [""] + body + tail)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5-coder:3b")
    ap.add_argument("--db", default="acme.duckdb")
    ap.add_argument("--context", default="context.md")
    args = ap.parse_args()

    con = duckdb.connect(args.db, read_only=True)
    full = h.schema_text(con)
    tiny = tiny_schema(con)
    big_context = open(args.context, encoding="utf-8").read()

    reference = next(q["reference_sql"] for q in json.load(open("questions.json"))
                     if q["prompt"] == QUESTION)
    expected, _ = h.run_sql(con, reference)

    conditions = [
        ("tiny schema, no context",        tiny, None,         False),
        ("tiny schema, one rule",          tiny, ONE_RULE,     False),
        ("full schema, one rule",          full, ONE_RULE,     False),
        ("full schema, full doc first",    full, big_context,  True),
        ("full schema, full doc last",     full, big_context,  False),
    ]

    print(f"model: {args.model}")
    print(f"question: {QUESTION}")
    print(f"the one fact that decides it: the column is {THE_FACT}\n")
    print(f"{'condition':30s} {'used the fact':14s} {'correct':8s}  prompt chars")
    print("-" * 78)

    rows = []
    for name, schema, context, first in conditions:
        p = prompt_for(QUESTION, schema, context, first)
        raw = h.ask_model(args.model, p)
        sql = h.clean_sql(raw)
        got, err = h.run_sql(con, sql)
        verdict, _ = h.classify(got, expected, err)
        used = THE_FACT in sql.lower()
        print(f"{name:30s} {('yes' if used else 'no'):14s} "
              f"{('yes' if verdict == 'pass' else 'no'):8s}  {len(p):>6,}")
        rows.append({"condition": name, "used_the_fact": used,
                     "correct": verdict == "pass", "prompt_chars": len(p), "sql": sql})

    con.close()
    json.dump(rows, open("floor_test.json", "w"), indent=2)

    print("\n" + "=" * 78)
    tiny_rule = rows[1]["used_the_fact"]
    full_rule = rows[2]["used_the_fact"]
    doc_first = rows[3]["used_the_fact"]
    doc_last = rows[4]["used_the_fact"]

    if not tiny_rule:
        print("CAPACITY. Given one table and one sentence naming the exact column, the")
        print("model still did not use it. Nothing about document length or wording is")
        print("the problem. A model this size cannot act on a written definition.")
    elif tiny_rule and not full_rule:
        print("DILUTION. The model used the fact with a small schema and lost it with the")
        print("full one. The document is fine; it is being drowned by 29 tables of schema.")
        print("Next: trim the schema to the tables each question needs, then rerun step 3.")
    elif full_rule and not doc_last:
        print("DOCUMENT SIZE. One short rule works, the full document does not. The")
        print("content is reaching the model but the long version is too much for it.")
        print("Next: cut context.md to the few lines each question actually needs.")
    elif doc_first and not doc_last:
        print("ORDERING. The document works when it comes before the schema and not after.")
        print("Next: change build_prompt in 03_benchmark.py to put context first, rerun.")
    else:
        print("The model used the fact. If the main benchmark still shows no gain, the")
        print("failures are elsewhere, so read the generated SQL per question.")

    print("\nwrote floor_test.json")


if __name__ == "__main__":
    main()
