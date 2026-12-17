"""Pull real sample rows of each vendor's raw input from S3 into eval/inputs/<vendor>.csv.

    .venv/bin/python eval/fetch_samples.py            # every vendor it can reach
    .venv/bin/python eval/fetch_samples.py cms

Needs the AWS credentials in .env. The rows are real records (people's names, CoreSignal's
LinkedIn data), so eval/inputs/ is git-ignored: never commit it. Each file holds ROWS rows in
a random order (fixed seed): the mapper sends the first 20 to Claude, and the fallback rules
check all of them.

Vendors not listed here have no raw input this machine can read: Doximity, Healthgrades and
Google Scholar are read from Mongo harvests, Crunchbase's S3 copies are archived (Glacier),
and B2B's dump path is set in the Airflow DAG. Put a CSV of their raw records at
eval/inputs/<vendor>.csv by hand and run_eval.py will score it.
"""

import csv
import gzip
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import app  # noqa: E402,F401  loads .env
import boto3  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402
from pyarrow import fs  # noqa: E402

INPUTS = ROOT / "eval" / "inputs"
ROWS = 2000
SEED = 7
REGION = "us-east-2"


def _s3():
    return boto3.client("s3", region_name=REGION)


def _pyarrow_fs():
    return fs.S3FileSystem(
        region=REGION,
        access_key=os.environ["AWS_ACCESS_KEY_ID"],
        secret_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        session_token=os.environ.get("AWS_SESSION_TOKEN"),
    )


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False, default=str)
    return str(v)


def _write(vendor, rows, columns, source):
    random.Random(SEED).shuffle(rows)
    rows = rows[:ROWS]
    INPUTS.mkdir(parents=True, exist_ok=True)
    path = INPUTS / f"{vendor}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for r in rows:
            w.writerow([_cell(r.get(c)) for c in columns])
    print(f"{vendor}: {len(rows)} rows, {len(columns)} columns -> {path}  (from {source})")


def cms():
    """The national file. One parquet file of the Delta table; rows from its first batch."""
    bucket, prefix = "etl-datahouse", "prod/profiles/cms/doctors_clinicians/delta/"
    key = next(o["Key"] for page in _s3().get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
               for o in page.get("Contents", [])
               if o["Key"].endswith(".parquet") and "_delta_log" not in o["Key"])
    f = pq.ParquetFile(f"{bucket}/{key}", filesystem=_pyarrow_fs())
    batch = next(f.iter_batches(batch_size=50_000))
    rows = batch.to_pylist()
    _write("cms", rows, batch.schema.names, f"s3://{bucket}/{key}")


def coresignal():
    """Raw member records: the first records of one country file of the latest delivery."""
    bucket = "coresignal-draup-deliveries"
    s3 = _s3()
    months = [p["Prefix"] for p in s3.list_objects_v2(Bucket=bucket, Prefix="linkedin/member/", Delimiter="/")
              .get("CommonPrefixes", [])]
    month = sorted(months)[-1]
    files = [o for o in s3.list_objects_v2(Bucket=bucket, Prefix=month, MaxKeys=200).get("Contents", [])
             if o["Key"].endswith(".json.gz")]
    # Read from the start only; the smallest file of at least 5 MB holds enough records.
    small = min((o for o in files if o["Size"] >= 5_000_000), key=lambda o: o["Size"])
    body = s3.get_object(Bucket=bucket, Key=small["Key"])["Body"]
    rows, columns = [], []
    with gzip.GzipFile(fileobj=body) as g:
        for line in g:
            rec = json.loads(line)
            rows.append(rec)
            for k in rec:
                if k not in columns:
                    columns.append(k)
            if len(rows) >= ROWS:
                break
    _write("coresignal", rows, columns, f"s3://{bucket}/{small['Key']}")


FETCHERS = {"cms": cms, "coresignal": coresignal}

if __name__ == "__main__":
    for name in sys.argv[1:] or list(FETCHERS):
        if name not in FETCHERS:
            print(f"{name}: no fetcher (see the module docstring)")
            continue
        try:
            FETCHERS[name]()
        except Exception as e:
            print(f"{name}: FAILED {type(e).__name__}: {str(e)[:200]}")
