"""Export manifests for leased CSV snapshots."""
from hashlib import sha256
import json


def manifest_row(row):
    return {
        "row_id": row.row_id,
        "revision": row.revision,
        "account": row.account,
        "amount": format(row.amount, "f"),
        "note": row.note,
        "start": row.start,
        "end": row.end,
    }


def build_manifest(view):
    body = {
        "lease_id": view.lease_id,
        "session_id": view.session_id,
        "generation": view.generation,
        "complete": view.complete,
        "gaps": list(view.gaps),
        "rows": [manifest_row(row) for row in view.rows],
    }
    text = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    body["digest"] = sha256(text.encode()).hexdigest()
    return body


def manifest_ids(manifest):
    return tuple(row["row_id"] for row in manifest["rows"])


def manifest_gap_ranges(manifest):
    return tuple((gap["start"], gap["end"]) for gap in manifest["gaps"])


def manifest_is_complete(manifest):
    return manifest["complete"] and not manifest["gaps"]


def manifest_total(manifest):
    from decimal import Decimal
    return sum((Decimal(row["amount"]) for row in manifest["rows"]), Decimal("0"))


def manifest_accounts(manifest):
    return tuple(sorted({row["account"] for row in manifest["rows"]}))


def manifest_ranges(manifest):
    return tuple((row["start"], row["end"]) for row in manifest["rows"])


def manifest_row_index(manifest):
    return {row["row_id"]: row for row in manifest["rows"]}


def manifest_revision_map(manifest):
    return {row["row_id"]: row["revision"] for row in manifest["rows"]}


def manifest_multiline_rows(manifest):
    return tuple(row["row_id"] for row in manifest["rows"] if "\n" in row["note"] or "\r" in row["note"])


def compare_manifests(left, right):
    return {
        "same_generation": left["generation"] == right["generation"],
        "same_digest": left["digest"] == right["digest"],
        "same_ids": manifest_ids(left) == manifest_ids(right),
    }


def manifest_summary(manifest):
    return {
        "generation": manifest["generation"],
        "complete": manifest_is_complete(manifest),
        "rows": len(manifest["rows"]),
        "gaps": len(manifest["gaps"]),
        "digest": manifest["digest"],
    }


def require_complete_manifest(manifest):
    if not manifest_is_complete(manifest):
        raise ValueError("manifest is incomplete")
    return manifest


def row_ids_by_account(manifest):
    result = {}
    for row in manifest["rows"]:
        result.setdefault(row["account"], []).append(row["row_id"])
    return {key: tuple(values) for key, values in sorted(result.items())}


def empty_manifest():
    return {
        "lease_id": "",
        "session_id": "",
        "generation": 0,
        "complete": False,
        "gaps": [],
        "rows": [],
        "digest": "",
    }
