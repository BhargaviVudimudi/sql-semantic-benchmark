"""
Step 3: the measurement.

Asks a local model to write SQL for each benchmark question, twice:

  bare     the model is given the database schema and nothing else
  context  the model is given the schema plus context.md, the written definitions

Both answers are executed against DuckDB and compared to the reference SQL that
data.world published. The output is an accuracy figure for each run and, more
usefully, a breakdown of how each one failed.

    python 03_benchmark.py --model qwen2.5-coder:3b
    python 03_benchmark.py --model qwen2.5-coder:3b --quadrant LQLS
    python 03_benchmark.py --model qwen2.5-coder:7b --runs bare

Requires Ollama running locally. Temperature is pinned to 0 so a rerun gives
the same answers, which a benchmark needs.
"""

import argparse
import json
import re
import time
import urllib.request
import urllib.error

import duckdb

OLLAMA = "http://localhost:11434/api/generate"

# Two reference queries use SQL Server syntax that DuckDB will not parse
# (DATEDIFF with a bare unit, and a date literal). They are excluded rather
# than quietly dropped, and the count is reported at the end.
DIALECT_SKIP_NOTE = "reference SQL uses a dialect DuckDB cannot parse"


def schema_text(con):
    """Describe the database the way you would to a person: table by table,
    column name and type. Generated from the database itself rather than from
    the DDL file, so it always matches what is actually queryable."""
    out = []
    tables = [r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema='main' ORDER BY table_name").fetchall()]
    for t in tables:
        cols = con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name=? ORDER BY ordinal_position", [t]).fetchall()
        body = ", ".join(f"{c} {d}" for c, d in cols)
        out.append(f"{t}({body})")
    return "\n".join(out)


def declared_keys_text(ddl_path, known_tables):
    """Pull PRIMARY KEY and FOREIGN KEY declarations out of the benchmark's DDL.

    The loaded database has no constraints, because the tables are built from
    CSVs. The DDL file does declare them, and an ordinary schema dump from a
    real database would include them, so a baseline that omits them is weaker
    than reality. This adds them back and nothing else.

    Only keys whose tables both exist in the loaded database are emitted. The
    DDL also references tables the benchmark does not ship (Claim_Offer,
    Coverage and a few others), and pointing the model at tables it cannot
    query would be worse than saying nothing.
    """
    text = open(ddl_path, encoding="utf-8").read()
    blocks = re.split(r"CREATE\s+TABLE\s+", text)[1:]
    pks, fks = [], []
    for block in blocks:
        name = re.match(r"(\w+)", block)
        if not name:
            continue
        table = name.group(1)
        if table not in known_tables:
            continue
        for cols in re.findall(r"PRIMARY\s+KEY\s*\(([^)]*)\)", block, re.I):
            cols = ", ".join(c.strip().split()[0] for c in cols.split(",") if c.strip())
            pks.append(f"  {table}({cols})")
        for cols, ref_t, ref_c in re.findall(
                r"FOREIGN\s+KEY\s*\(([^)]*)\)\s*REFERENCES\s+(\w+)\s*\(([^)]*)\)",
                block, re.I):
            if ref_t not in known_tables:
                continue
            if ref_t == table and cols.strip() == ref_c.strip():
                continue  # a table declaring a key on itself says nothing
            cols = ", ".join(c.strip().split()[0] for c in cols.split(",") if c.strip())
            ref_c = ", ".join(c.strip().split()[0] for c in ref_c.split(",") if c.strip())
            line = f"  {table}({cols}) -> {ref_t}({ref_c})"
            if line not in fks:
                fks.append(line)
    out = []
    if pks:
        out += ["", "Primary keys:"] + pks
    if fks:
        out += ["", "Foreign keys:"] + sorted(fks)
    return "\n".join(out)


def build_prompt(question, schema, context=None):
    parts = [
        "You are writing SQL for a DuckDB database.",
        "",
        "Schema:",
        schema,
    ]
    if context:
        parts += ["", "Notes on what the data means:", context]
    parts += [
        "",
        f"Question: {question}",
        "",
        "Reply with a single SQL query and nothing else. No explanation, no markdown.",
    ]
    return "\n".join(parts)


def ask_model(model, prompt, timeout=300, num_ctx=None):
    options = {"temperature": 0}
    if num_ctx:
        options["num_ctx"] = num_ctx
    body = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": options,
    }).encode()
    req = urllib.request.Request(OLLAMA, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["response"]


def clean_sql(text):
    """Models wrap SQL in markdown fences however firmly you ask them not to."""
    m = re.search(r"```(?:sql)?\s*(.+?)```", text, re.S | re.I)
    if m:
        text = m.group(1)
    text = text.strip()
    # Drop any prose before the first statement keyword.
    m = re.search(r"\b(SELECT|WITH)\b", text, re.I)
    if m:
        text = text[m.start():]
    return text.rstrip().rstrip(";").strip()


def normalise(rows):
    """Compare result sets without caring about row order or column names.

    Values are stringified and floats rounded, because a model writing
    ROUND(x, 2) where the reference did not should not count as a wrong answer
    to a business question.
    """
    out = []
    for row in rows:
        vals = []
        for v in row:
            if isinstance(v, float):
                vals.append(f"{v:.4f}")
            elif v is None:
                vals.append("")
            else:
                vals.append(str(v).strip())
        out.append(tuple(vals))
    return sorted(out)


def run_sql(con, sql):
    try:
        return con.execute(sql).fetchall(), None
    except Exception as e:
        return None, str(e).split("\n")[0][:160]


def classify(generated, expected, gen_err):
    """Why did it fail. This matters more than the score."""
    if gen_err:
        low = gen_err.lower()
        if "does not have a column" in low or "not found in from" in low or "referenced column" in low:
            return "fail", "wrong or invented column"
        if "does not exist" in low or "table with name" in low:
            return "fail", "wrong or invented table"
        if "syntax error" in low or "parser error" in low:
            return "fail", "invalid SQL"
        return "fail", "query error"
    g, e = normalise(generated), normalise(expected)
    if g == e:
        return "pass", ""
    if not g and e:
        return "fail", "returned nothing"
    if len(g[0]) != len(e[0]):
        return "fail", "wrong number of columns"
    if set(e).issubset(set(g)):
        return "fail", "right rows plus extra ones"
    if set(g).issubset(set(e)):
        return "fail", "missing rows"
    return "fail", "wrong values"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5-coder:3b")
    ap.add_argument("--db", default="acme.duckdb")
    ap.add_argument("--questions", default="questions.json")
    ap.add_argument("--context", default="context.md")
    ap.add_argument("--quadrant", help="only run one, e.g. LQLS")
    ap.add_argument("--limit", type=int, help="only the first N questions")
    ap.add_argument("--runs", default="bare,context", help="which set-ups to run")
    ap.add_argument("--schema", default="introspect", choices=["introspect", "keys"],
                    help="introspect: table and column names and types, the default. "
                         "keys: the same plus the primary and foreign keys the source "
                         "DDL declares. Needs --ddl.")
    ap.add_argument("--ddl", default="cwd-benchmark-data/ACME_Insurance/DDL/ACME_small.ddl",
                    help="the benchmark DDL, read only when --schema keys")
    ap.add_argument("--timeout", type=int, default=300,
                    help="seconds to wait for one answer. A long context document needs more.")
    ap.add_argument("--num-ctx", type=int, dest="num_ctx",
                    help="context window in tokens. Leave unset to use the model's own default. "
                         "Set it when a prompt may be longer than that default, otherwise "
                         "the prompt is silently truncated and the run is meaningless.")
    ap.add_argument("--out", default="results.json")
    args = ap.parse_args()

    con = duckdb.connect(args.db, read_only=True)
    schema = schema_text(con)
    if args.schema == "keys":
        known = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='main'").fetchall()}
        extra = declared_keys_text(args.ddl, known)
        if not extra.strip():
            raise SystemExit(f"No usable key declarations found in {args.ddl}")
        schema = schema + "\n" + extra
        print(f"Schema includes the keys declared in {args.ddl}.\n")
    questions = json.load(open(args.questions))

    if args.quadrant:
        questions = [q for q in questions if q["quadrant"] == args.quadrant]
    if args.limit:
        questions = questions[: args.limit]

    try:
        context = open(args.context, encoding="utf-8").read()
    except FileNotFoundError:
        context = None
        print(f"No {args.context} found, so the context run will be skipped.\n")

    runs = [r for r in args.runs.split(",") if r != "context" or context]

    longest = len(build_prompt("x" * 120, schema, context)) if context else len(build_prompt("x" * 120, schema))
    print(f"Longest prompt is about {longest:,} characters, roughly {longest // 4:,} tokens.")
    if args.num_ctx:
        print(f"Context window pinned to {args.num_ctx:,} tokens.\n")
    else:
        print("Context window not set, so the model's own default applies. If that default is\n"
              "smaller than the figure above, the prompt is silently truncated. Check with\n"
              f"  ollama show {args.model}\n")

    results, skipped = [], 0
    for i, q in enumerate(questions, 1):
        expected, ref_err = run_sql(con, q["reference_sql"])
        if ref_err:
            skipped += 1
            print(f"[{i}/{len(questions)}] skipped, {DIALECT_SKIP_NOTE}")
            continue

        print(f"[{i}/{len(questions)}] {q['quadrant']}  {q['prompt'][:68]}")
        row = {"id": q["id"], "quadrant": q["quadrant"], "prompt": q["prompt"]}

        for run in runs:
            prompt = build_prompt(q["prompt"], schema, context if run == "context" else None)
            t0 = time.time()
            try:
                raw = ask_model(args.model, prompt, timeout=args.timeout,
                                num_ctx=args.num_ctx)
            except urllib.error.URLError as e:
                raise SystemExit(f"Cannot reach Ollama at {OLLAMA}. Is it running?  ({e})")
            took = time.time() - t0

            sql = clean_sql(raw)
            got, err = run_sql(con, sql)
            verdict, why = classify(got, expected, err)
            row[run] = {"sql": sql, "verdict": verdict, "why": why,
                        "seconds": round(took, 1), "error": err}
            mark = "pass" if verdict == "pass" else f"fail, {why}"
            print(f"         {run:8s} {mark:34s} {took:5.1f}s")

        results.append(row)

    con.close()
    json.dump({"model": args.model, "schema": args.schema,
               "context_file": args.context if "context" in runs else None,
               "runs": runs, "results": results},
              open(args.out, "w"), indent=2)

    # Summary
    print("\n" + "=" * 62)
    print(f"model: {args.model}   questions scored: {len(results)}"
          + (f"   skipped: {skipped}" if skipped else ""))
    print()
    for run in runs:
        n = sum(1 for r in results if r[run]["verdict"] == "pass")
        pct = (n / len(results) * 100) if results else 0
        print(f"  {run:8s} {n:>3} / {len(results)}   {pct:5.1f}%")

    quads = sorted({r["quadrant"] for r in results})
    if len(quads) > 1:
        print("\n  by quadrant")
        head = "   ".join(f"{run:>8s}" for run in runs)
        print(f"            {head}")
        for q in quads:
            sub = [r for r in results if r["quadrant"] == q]
            cells = "   ".join(
                f"{sum(1 for r in sub if r[run]['verdict']=='pass'):>4}/{len(sub):<3}"
                for run in runs)
            print(f"    {q}    {cells}")

    print("\n  how it failed")
    for run in runs:
        reasons = {}
        for r in results:
            if r[run]["verdict"] != "pass":
                reasons[r[run]["why"]] = reasons.get(r[run]["why"], 0) + 1
        if reasons:
            print(f"    {run}:")
            for why, n in sorted(reasons.items(), key=lambda kv: -kv[1]):
                print(f"      {n:>3}  {why}")

    print(f"\nwrote {args.out}")
    print("\nThe failure breakdown is the useful part. A score says how often it was")
    print("wrong. The breakdown says what writing the definitions down would fix.")


if __name__ == "__main__":
    main()
