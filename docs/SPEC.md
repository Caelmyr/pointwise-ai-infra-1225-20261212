# CSV Contract

Header: `row_id,revision,account,amount,note`.

Records use UTF-8 CSV quoting. LF and CRLF inside quotes belong to the field.
Each physical record retains an absolute half-open byte range. Missing
unfinished records remain in pending state. The current baseline publishes only
when the header and every data row are valid.

HTTP exposes health, routes, status, snapshot lease, stream start, chunk, and
publish endpoints under `/v1`.
