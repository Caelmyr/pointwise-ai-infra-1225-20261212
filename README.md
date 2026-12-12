# Csvflow

## Local Python

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v
PYTHONPATH=src python3 -m csvflow demo
PYTHONPATH=src python3 -m csvflow fuzz --seed 41 --turns 16
PYTHONPATH=src python3 -m csvflow bench --rows 1000 --width 17 --runs 3
PYTHONPATH=src python3 -m csvflow scenario --strategy A
PYTHONPATH=src python3 -m csvflow scenario --strategy B
```

The demo imports a multiline CSV, publishes a snapshot, leases it, and runs the
bad-row batch through both adoption strategies including absolute-range
repair.

## Bad-row strategies

* `A` adopts valid rows in a partial snapshot and exposes the bad-record gaps.
* `B` keeps the previous complete snapshot and requires a suffix repair from the
  first bad record to the batch end.

The strategy is chosen at stream start and stored with the session.

## CLI repair workflow

```bash
PYTHONPATH=src python3 -m csvflow --db ./csv.db start s1 --strategy A
PYTHONPATH=src python3 -m csvflow --db ./csv.db chunk s1 <data_b64> --width 5
PYTHONPATH=src python3 -m csvflow --db ./csv.db publish s1
PYTHONPATH=src python3 -m csvflow --db ./csv.db repair s1 63 88 <replacement_b64>
PYTHONPATH=src python3 -m csvflow --db ./csv.db publish s1
PYTHONPATH=src python3 -m csvflow --db ./csv.db lease s1
```

Repair data must be base64 and its byte length must match the half-open range.
Identical bytes replay idempotently; conflicting bytes are rejected.

## Operations

```bash
PYTHONPATH=src python3 -m csvflow --db ./csv.db serve --port 24545
```

HTTP endpoints under `/v1`: `streams/start`, `streams/chunk`, `streams/repair`,
`streams/publish`, `leases`, plus `status` and lease reads.

## Optional Docker

```bash
docker compose up --build
```
