"""
Step 1: load the benchmark CSVs into DuckDB.

    python 01_load.py --data ../cwd-benchmark-data/ACME_Insurance/data

Creates acme.duckdb with one table per CSV. No server, no install beyond pip.
"""
import argparse, glob, os
import duckdb


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="the benchmark's ACME_Insurance/data folder")
    ap.add_argument("--db", default="acme.duckdb")
    args = ap.parse_args()

    if os.path.exists(args.db):
        os.remove(args.db)
    con = duckdb.connect(args.db)

    paths = sorted(glob.glob(os.path.join(args.data, "*.csv")))
    if not paths:
        raise SystemExit(f"No CSVs in {args.data}")

    for p in paths:
        table = os.path.splitext(os.path.basename(p))[0]
        con.execute(
            f'CREATE TABLE "{table}" AS SELECT * FROM read_csv_auto(?, sample_size=-1)', [p]
        )
        n = con.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
        print(f"  {table:28s} {n:>6,} rows")

    print(f"\nLoaded {len(paths)} tables into {args.db}")
    print("The data is deliberately tiny. This is a correctness test, not a performance one.")
    con.close()


if __name__ == "__main__":
    main()
