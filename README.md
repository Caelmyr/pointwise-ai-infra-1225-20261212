# Csvflow

## Local Python

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v
PYTHONPATH=src python3 -m csvflow demo
PYTHONPATH=src python3 -m csvflow fuzz --seed 41 --turns 16
PYTHONPATH=src python3 -m csvflow bench --rows 1000 --width 17 --runs 3
```

The demo imports a multiline CSV, publishes a snapshot, leases it, and shows a
bad-amount batch remaining withheld.

## Operations

```bash
PYTHONPATH=src python3 -m csvflow --db ./csv.db serve --port 24545
```

## Optional Docker

```bash
docker compose up --build
```
