# Csvflow Design

The record scanner tracks quote and escaped-quote state across chunks. The CSV
schema layer validates header, columns, UTF-8, identifiers and decimal amounts.
A structural quote checker rejects quotes inside unquoted fields, lone quotes
inside quoted fields and unclosed quotes. When an unclosed quote traps physical
lines in the scanner pending buffer, the schema recovery path splits the buffer
back into absolute-ranged lines so the bad line is localized and later valid
lines are still parsed.

Rows reconcile by `(row_id, revision)` and current views select the highest
revision.

The import policy implements two adoption strategies. Strategy A publishes a
partial snapshot whose digest covers both the adopted rows and the gap
signature, with one targeted repair range per bad record. Strategy B keeps the
prior snapshot and returns a single suffix repair range beginning at the first
fault. Repair fragments are stored separately from original record bytes;
reprocessing re-assembles each record from its original bytes plus every
overlapping fragment and reruns the full schema and reconciliation pipeline.

SQLite stores pending bytes, records, faults, rows, repair fragments,
snapshots and leases. A `strategy` column on the stream fixes the session
policy; an idempotent schema migration adds it to older databases. Leases
resolve their original snapshot generation, so publishing a new complete
snapshot never changes the rows visible through an existing lease.
