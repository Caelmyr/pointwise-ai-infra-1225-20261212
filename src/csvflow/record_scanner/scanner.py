"""Find record boundaries without splitting quoted CSV fields."""
from .contracts import MAX_RECORD_BYTES, CsvRecord, ScanSnapshot, StreamFault


class MultilineCsvScanner:
    def __init__(self):
        self._buffer = bytearray()
        self._position = 0
        self._quoted = False
        self._quote_pending = False
        self._fatal = False

    @classmethod
    def restore(cls, snapshot: ScanSnapshot) -> "MultilineCsvScanner":
        scanner = cls()
        scanner._buffer = bytearray(snapshot.pending)
        scanner._position = int(snapshot.position)
        scanner._quoted = bool(snapshot.quoted)
        scanner._quote_pending = bool(snapshot.quote_pending)
        scanner._fatal = bool(snapshot.fatal)
        return scanner

    def snapshot(self) -> ScanSnapshot:
        return ScanSnapshot(
            bytes(self._buffer),
            self._position,
            self._quoted,
            self._quote_pending,
            self._fatal,
        )

    def feed(self, chunk: bytes):
        if not isinstance(chunk, (bytes, bytearray, memoryview)):
            raise TypeError("CSV chunk must be bytes-like")
        if self._fatal:
            return (), ()
        records = []
        faults = []
        for value in chunk:
            self._buffer.append(value)
            if len(self._buffer) > MAX_RECORD_BYTES and not self._quoted:
                faults.append(StreamFault(
                    self._position,
                    self._position + len(self._buffer),
                    "record-too-long",
                ))
                self._fatal = True
                self._buffer.clear()
                break
            if self._quoted:
                if self._quote_pending:
                    self._quote_pending = False
                    if value == 34:
                        continue
                    self._quoted = False
                if value == 34:
                    self._quote_pending = True
                    continue
                continue
            if value == 34:
                self._quoted = True
            elif value == 10:
                raw = bytes(self._buffer)
                records.append(CsvRecord(
                    self._position,
                    self._position + len(raw),
                    raw,
                ))
                self._position += len(raw)
                self._buffer.clear()
                self._quote_pending = False
        return tuple(records), tuple(faults)
