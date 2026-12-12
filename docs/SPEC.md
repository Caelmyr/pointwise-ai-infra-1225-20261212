# CSV Contract

Header: `row_id,revision,account,amount,note`.

Records use UTF-8 CSV quoting. LF and CRLF inside quotes belong to the field.
Each physical record retains an absolute half-open byte range. Missing
unfinished records remain in pending state.

## Adoption strategies

Every session picks one strategy when it starts; the choice is persisted and
cannot change for that session.

* **Strategy A — partial adoption.** Every valid row is published immediately in
  a partial snapshot. The bad records are named as gaps with their absolute
  ranges, and repair requests target exactly those records (`[start,end)` per
  bad record). Leases on the partial snapshot expose the gap list.
* **Strategy B — withhold.** The previous complete snapshot stays current. A
  batch containing any fault publishes no new rows and asks for a single suffix
  repair from the first bad record to the end of the batch.

## Range repair

`repair(session_id, start, end, data_b64)` replaces the bytes of one absolute
half-open range within the same session.

* `len(data)` must equal `end - start`.
* Replaying the identical bytes is idempotent.
* Overlapping a stored repair with different bytes is a conflict and rejected.
* Ranges must align to closed record boundaries and fall inside the currently
  outstanding repair ranges; already-complete bytes cannot be rewritten.
* Repaired bytes are re-scanned and re-validated, then published through the
  normal `publish` path.

## Fault localization

Invalid UTF-8, invalid amounts, wrong field counts, malformed quotes and
unfinished tail records each produce a fault carrying the offending absolute
range and a reason. A bad line never swallows the records that follow it.

HTTP exposes health, routes, status, snapshot lease, stream start, chunk,
repair, stream publish and lease endpoints under `/v1`.
