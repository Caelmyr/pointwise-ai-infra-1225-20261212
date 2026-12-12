# Csvflow Design

The record scanner tracks quote and escaped-quote state across chunks. The CSV
schema layer validates header, columns, UTF-8, identifiers and decimal amounts.
Rows reconcile by `(row_id, revision)` and current views select the highest
revision.

The complete-import policy creates snapshots only for clean closed batches.
SQLite stores pending bytes, records, faults, rows, snapshots and leases.
Leases resolve their original snapshot generation.

Current boundaries: partial-row adoption, range repair, and generation-aware
publishing remain for the requested feature work.
