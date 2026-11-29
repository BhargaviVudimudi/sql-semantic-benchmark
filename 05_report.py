"""
Rebuilds every number in the README from the raw result files.

    python 05_report.py                     the comparison table
    python 05_report.py --moved v2 v3       which questions changed between two runs
    python 05_report.py --sql "loss payment"   the SQL each run produced for one question

Standard library only. Reads nothing but results/*.json.
"""

import argparse
import glob
import json
import os
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")

# (label, filename, which run inside that file, what was added to the bare schema)
# Order matters: it is the order of the columns in the table.
SOURCES = [
    ("bare", "bare-and-v2.json", "bare", "no document"),
    ("keys", "ddl-keys.json", "bare", "no document, schema carries declared keys"),
    ("v1", "v1-lqls-only.json", "context", "contexts/v1.md"),
    ("v2", "bare-and-v2.json", "context", "contexts/v2.md"),
    ("v3", "v3.json", "context", "contexts/v3.md"),
    ("v4", "v4.json", "context", "contexts/v4.md"),
    ("owl", "ontology.json", "context",
     "cwd-benchmark-data/ACME_Insurance/ontology/insurance.ttl"),
    ("r2rml", "r2rml.json", "context",
     "cwd-benchmark-data/ACME_Insurance/data/data.world_P&C_Insurance_Ontology_V1.r2rml"),
]

QUADRANTS = ["LQLS", "HQLS", "LQHS", "HQHS"]
# The benchmark's own four-way split. The codes are its, the plain English is mine.
QUADRANT_MEANING = {
    "LQLS": "simple question, simple part of the schema",
    "HQLS": "hard question, simple part of the schema",
    "LQHS": "simple question, hard part of the schema",
    "HQHS": "hard question, hard part of the schema",
}


def load():
    """label -> {question id -> verdict record}, plus shared question metadata."""
    runs = OrderedDict()
    meta = {}
    for label, fname, run, doc in SOURCES:
        path = os.path.join(RESULTS, fname)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            blob = json.load(fh)
        rows = {}
        for r in blob["results"]:
            if run not in r:
                continue
            rows[r["id"]] = r[run]
            meta[r["id"]] = {"quadrant": r["quadrant"], "prompt": r["prompt"].strip()}
        if rows:
            runs[label] = {"rows": rows, "doc": doc, "model": blob.get("model", "?")}
    return runs, meta


def passed(rec):
    return rec.get("verdict") == "pass"


def doc_size(doc):
    if doc.startswith("no document"):
        return 0
    path = os.path.join(HERE, doc)
    return os.path.getsize(path) if os.path.exists(path) else None


def table(runs, meta):
    full = max((len(v["rows"]) for v in runs.values()), default=0)

    print("model:", ", ".join(sorted({v["model"] for v in runs.values()})))
    print()
    print("Document sizes")
    for label, v in runs.items():
        n = doc_size(v["doc"])
        size = "        " if n == 0 else (f"{n:>6,} B" if n else "   (?) ")
        print(f"  {label:<5} {size}  {v['doc']}")
    print()

    labels = list(runs)
    width = max(13, max(len(l) for l in labels) + 9)
    print("Accuracy by quadrant")
    print("  " + "code".ljust(6) + "what it means".ljust(42)
          + "n".rjust(3) + "  " + "".join(l.rjust(width) for l in labels))

    for qd in QUADRANTS:
        ids = sorted(i for i, m in meta.items() if m["quadrant"] == qd)
        cells = []
        for label in labels:
            rows = runs[label]["rows"]
            have = [i for i in ids if i in rows]
            if not have:
                cells.append("-".rjust(width))
                continue
            got = sum(passed(rows[i]) for i in have)
            cells.append(f"{got}/{len(have)} {100.0 * got / len(have):5.1f}%".rjust(width))
        print("  " + qd.ljust(6) + QUADRANT_MEANING[qd].ljust(42)
              + str(len(ids)).rjust(3) + "  " + "".join(cells))

    cells = []
    for label in labels:
        rows = runs[label]["rows"]
        got = sum(passed(r) for r in rows.values())
        cells.append(f"{got}/{len(rows)} {100.0 * got / len(rows):5.1f}%".rjust(width))
    print("  " + "ALL".ljust(6) + "every question".ljust(42)
          + str(len(meta)).rjust(3) + "  " + "".join(cells))

    partial = [l for l, v in runs.items() if len(v["rows"]) < full]
    if partial:
        print()
        for label in partial:
            rows = runs[label]["rows"]
            qds = sorted({meta[i]["quadrant"] for i in rows})
            print(
                f"  note: {label} was run on {len(rows)} of {full} questions "
                f"({', '.join(qds)} only), so its ALL row is not comparable."
            )

    print()
    print("Why the failures failed")
    for label in labels:
        rows = runs[label]["rows"]
        c = Counter((r.get("why") or "").strip() or "unclassified" for r in rows.values() if not passed(r))
        if not c:
            print(f"  {label:<5} no failures")
            continue
        parts = ", ".join(f"{k} x{v}" for k, v in c.most_common())
        print(f"  {label:<5} {parts}")



def moved(runs, meta, a, b):
    for label in (a, b):
        if label not in runs:
            sys.exit(f"no results for '{label}'. available: {', '.join(runs)}")
    ra, rb = runs[a]["rows"], runs[b]["rows"]
    shared = sorted(set(ra) & set(rb), key=lambda i: (meta[i]["quadrant"], meta[i]["prompt"]))
    if not shared:
        sys.exit(f"{a} and {b} share no questions")

    gained = [i for i in shared if not passed(ra[i]) and passed(rb[i])]
    lost = [i for i in shared if passed(ra[i]) and not passed(rb[i])]

    print(f"{a} -> {b}, over the {len(shared)} questions both ran")
    print(f"  fixed:     {len(gained)}")
    print(f"  broken:    {len(lost)}")
    print(f"  net:       {len(gained) - len(lost):+d}")

    for title, ids in (("FIXED by " + b, gained), ("BROKEN by " + b, lost)):
        if not ids:
            continue
        print()
        print(title)
        for i in ids:
            print(f"  [{meta[i]['quadrant']}] {meta[i]['prompt'][:92]}")
            before = "pass" if passed(ra[i]) else (ra[i].get("why") or "fail")
            after = "pass" if passed(rb[i]) else (rb[i].get("why") or "fail")
            print(f"           {a}: {before}   ->   {b}: {after}")


def show_sql(runs, meta, needle):
    hits = [
        i for i, m in meta.items()
        if needle.lower() in m["prompt"].lower() or needle == i
    ]
    if not hits:
        sys.exit(f"no question matches {needle!r}")
    for i in hits:
        print("=" * 76)
        print(f"[{meta[i]['quadrant']}] {meta[i]['prompt']}")
        for label, v in runs.items():
            rec = v["rows"].get(i)
            if rec is None:
                continue
            mark = "PASS" if passed(rec) else "FAIL: " + (rec.get("why") or rec.get("error") or "?")
            print()
            print(f"--- {label}  {mark}")
            print((rec.get("sql") or "").strip() or "(no SQL)")
        print()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--moved", nargs=2, metavar=("FROM", "TO"), help="compare two runs question by question")
    ap.add_argument("--sql", metavar="TEXT", help="print the SQL every run produced for a question")
    args = ap.parse_args()

    if not os.path.isdir(RESULTS):
        sys.exit(f"no results directory at {RESULTS}")
    runs, meta = load()
    if not runs:
        sys.exit(f"no result files found in {RESULTS}. expected: " + ", ".join(sorted({s[1] for s in SOURCES})))

    if args.sql:
        show_sql(runs, meta, args.sql)
    elif args.moved:
        moved(runs, meta, *args.moved)
    else:
        table(runs, meta)


if __name__ == "__main__":
    main()
