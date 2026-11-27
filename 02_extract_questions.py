"""
Step 2: pull the questions and their reference SQL out of the benchmark's Turtle file.

    python 02_extract_questions.py --ttl ../cwd-benchmark-data/ACME_Insurance/investigation/acme-benchmark.ttl

Writes questions.json: 44 questions, each with the reference SQL and SPARQL that
data.world published as the correct answer, plus the difficulty quadrant.

The quadrant comes from the query title. HQLS means high question complexity
against low schema complexity, LQHS the reverse, and so on. It is the
classification used in the original papers, so the four groups can be scored
separately rather than averaged into one number that hides where it failed.
"""
import argparse, json, re, collections
from rdflib import Graph, Namespace, RDF

QandA = Namespace("http://models.data.world/benchmarks/QandA#")
DWT = Namespace("https://templates.data.world/")
DCT = Namespace("http://purl.org/dc/terms/")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ttl", required=True)
    ap.add_argument("--out", default="questions.json")
    args = ap.parse_args()

    g = Graph()
    g.parse(args.ttl, format="turtle")

    queries = {}
    for q in set(g.subjects(RDF.type, None)):
        types = set(g.objects(q, RDF.type))
        if DWT.SqlQuery in types or DWT.SparqlQuery in types:
            queries[q] = {
                "lang": "SQL" if DWT.SqlQuery in types else "SPARQL",
                "text": str(next(g.objects(q, QandA.queryText), "")),
                "title": str(next(g.objects(q, DCT.title), "")),
            }

    rows = []
    for inq in g.subjects(RDF.type, QandA.Inquiry):
        expected = [queries[e] for e in g.objects(inq, QandA.expects) if e in queries]
        sql = [e for e in expected if e["lang"] == "SQL"]
        sparql = [e for e in expected if e["lang"] == "SPARQL"]
        title = (sql or sparql or [{"title": ""}])[0]["title"]
        m = re.match(r"^([HL]Q[HL]S)", title)
        rows.append({
            "id": str(inq).split("IQ_")[-1][:8],
            "quadrant": m.group(1) if m else "?",
            "prompt": str(next(g.objects(inq, QandA.prompt), "")),
            "reference_sql": sql[0]["text"] if sql else None,
            "reference_sparql": sparql[0]["text"] if sparql else None,
        })

    rows.sort(key=lambda r: (r["quadrant"], r["prompt"]))
    json.dump(rows, open(args.out, "w"), indent=2)

    print(f"{len(rows)} questions, {sum(1 for r in rows if r['reference_sql'])} with reference SQL")
    for q, n in sorted(collections.Counter(r["quadrant"] for r in rows).items()):
        print(f"  {q}: {n}")
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
