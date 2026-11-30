#!/usr/bin/env python3
"""Build a portable vehicle archive from its local evidence manifests (standard library)."""

import argparse
import collections
import contextlib
import csv
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import sys
import tempfile
from urllib.parse import urlsplit


SKILL = Path(__file__).resolve().parents[1]
COLUMNS = {
    "records": "id kind name source_url publisher market period family generation chassis description aliases_json field_sources_json manifest source_line raw_json".split(),
    "names": "record_id name_type name source_url manifest source_line".split(),
    "dimensions": "record_id dimension raw mm source_url locator manifest source_line raw_json".split(),
    "assets": "id kind status path sha256 title source_url original_url credit rights width_px height_px manifest source_line raw_json".split(),
    "links": "record_id asset_id scope note manifest source_line raw_json".split(),
    "coverage": "scope source_url status note manifest source_line raw_json".split(),
}
PRIMARY = {"records": "id", "names": "record_id, name", "dimensions": "record_id, dimension",
           "assets": "id", "links": "record_id, asset_id, scope", "coverage": "source_line"}
INDICES = {"records": ("name", "kind", "family", "chassis", "market", "source_url"),
           "names": ("name",), "dimensions": ("dimension, mm", "source_url"),
           "assets": ("kind, status", "sha256", "source_url"),
           "links": ("asset_id", "scope"), "coverage": ("status", "source_url")}
MANIFESTS = ("records", "assets", "links", "coverage")
OUTPUTS = ("index.html", "data/catalog.js", "data/archive.sqlite", "data/summary.json",
           *(f"data/{name}.csv" for name in COLUMNS))
LEDGER = "data/.vehicle-archive-build.json"
LOCK = "data/.vehicle-archive.lock"
OWNER = "vehicle-brand-archive/1"
NUMBER = r"\d[\d,.]*(?:\s\d{3})*"
UNIT = r"(?:mm|cm|m|in|inches|ft|毫米|厘米|公分|米|英寸|英尺|[′″\x22])?"
EXPLICIT_RANGE = re.compile(rf"{NUMBER}\s*{UNIT}\s*(?:[-–—~～至到]|\bto\b)\s*{NUMBER}\s*{UNIT}", re.I)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def object_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def decode(text):
    def invalid(value):
        raise ValueError(f"invalid JSON number {value}")
    obj = json.loads(text, object_pairs_hook=object_pairs, parse_constant=invalid)
    if not isinstance(obj, dict):
        raise ValueError("expected a JSON object")
    # Reject overflowed floats and unpaired surrogates before publishing browser or SQL data.
    encode(obj).encode("utf-8")
    return obj


def read_manifests(root):
    result = {}
    for name in ("archive", *MANIFESTS):
        path = root / (name + (".json" if name == "archive" else ".jsonl"))
        if not path.exists() and not path.is_symlink() and name not in ("archive", "records"):
            result[name] = []
            continue
        if not path.is_file() or not inside(path, root):
            raise ValueError(f"{path.name}: expected a file inside the archive")
        if name == "archive":
            try:
                result["meta"] = decode(path.read_text(encoding="utf-8-sig"))
            except (ValueError, UnicodeError) as error:
                raise ValueError(f"{path.name}: {error}") from error
            continue
        rows = []
        with path.open(encoding="utf-8-sig") as f:
            for number, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    rows.append((number, decode(line)))
                except (ValueError, UnicodeError) as error:
                    raise ValueError(f"{path.name}:{number}: {error}") from error
        result[name] = rows
    if not result["records"]:
        raise ValueError("records.jsonl: expected at least one evidence record")
    return result


def inside(path, root):
    return path.resolve().is_relative_to(root)


def safe_path(raw, root):
    win = PureWindowsPath(raw)
    if (not raw or "\\" in raw or win.drive or Path(raw).is_absolute()
            or any(p in ("", ".", "..") for p in raw.split("/")) or ":" in raw
            or re.search(r"[\x00-\x1f\x7f]", raw)):
        raise ValueError(f"unsafe relative asset path {raw!r}")
    path = root / raw
    if not inside(path, root) or path.resolve().relative_to(root).as_posix().casefold() in RESERVED:
        raise ValueError(f"escaping or reserved asset path {raw!r}")
    return path


RESERVED = {*OUTPUTS, LEDGER, LOCK, "data/verification.json", "archive.json", *(name + ".jsonl" for name in MANIFESTS)}


def field(obj, key):
    val = obj.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"{key}: expected a nonempty string")
    return val


def url(obj, key="source_url"):
    val = field(obj, key)
    parsed = urlsplit(val)
    if (parsed.scheme.lower() not in ("https", "http") or not parsed.hostname
            or any(c.isspace() for c in val) or re.search(r"[\x00-\x1f\x7f]", val)):
        raise ValueError(f"{key}: expected an absolute HTTP(S) source URL")
    return val


def options(obj, key, values):
    if field(obj, key) not in values:
        raise ValueError(f"{key}: expected one of {', '.join(values)}")


def stable_id(obj, key):
    ident = field(obj, key)
    if ident != ident.strip() or re.search(r"[\x00-\x1f\x7f]", ident):
        raise ValueError(f"{key}: invalid whitespace or control character")
    return ident


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def positive_number(n):
    return type(n) in (int, float) and n > 0 and math.isfinite(n)


def column_value(value):
    if isinstance(value, (list, dict, bool)):
        return encode(value)
    return value


def build_rows(inputs, root):
    for k in ("brand", "date", "scope"):
        try:
            field(inputs["meta"], k)
        except ValueError as error:
            raise ValueError(f"archive.json: {error}") from error
    tables = {t: [] for t in COLUMNS}
    seen = {name: set() for name in ("records", "assets", "links")}
    hashes = {}

    def add(table, data, obj, manifest, line):
        row = {**data, "manifest": manifest, "source_line": line}
        if "raw_json" in COLUMNS[table]:
            row["raw_json"] = encode(obj)
        tables[table].append({c: column_value(row.get(c)) for c in COLUMNS[table]})

    for name in MANIFESTS:
        manifest = name + ".jsonl"
        for line, obj in inputs[name]:
            try:
                key = None
                if name in ("records", "assets"):
                    key = stable_id(obj, "id")
                if name == "links":
                    key = (stable_id(obj, "record_id"), stable_id(obj, "asset_id"), field(obj, "scope"))
                if key is not None:
                    if key in seen[name]:
                        raise ValueError(f"duplicate {name} identifier {key!r}")
                    seen[name].add(key)
                if name != "links":
                    url(obj)
                data = dict(obj)
                if name == "records":
                    model = field(obj, "name")
                    kind = field(obj, "kind")
                    aliases = obj.get("aliases")
                    if aliases is not None and (not isinstance(aliases, list) or not all(isinstance(a, str) and a.strip() for a in aliases)):
                        raise ValueError("aliases: expected a list of nonempty strings")
                    sources = obj.get("field_sources")
                    if sources is not None and not isinstance(sources, dict):
                        raise ValueError("field_sources: expected an object")
                    data["aliases_json"] = encode(aliases) if aliases is not None else None
                    data["field_sources_json"] = encode(sources) if sources is not None else None
                    if kind not in ("registration", "social"):
                        distinct = dict.fromkeys([model, *(aliases or [])])
                        for spelling in distinct:
                            add("names", {"record_id": key, "name_type": "primary" if spelling == model else "alias",
                                          "name": spelling, "source_url": obj["source_url"]}, obj, manifest, line)
                    dims = obj.get("dimensions")
                    if dims is not None and not isinstance(dims, dict):
                        raise ValueError("dimensions: expected an object")
                    for dim, spec in (dims or {}).items():
                        if not dim.strip() or not isinstance(spec, dict):
                            raise ValueError(f"dimensions.{dim}: expected a named dimension object")
                        raw = field(spec, "raw")
                        mm = spec.get("mm")
                        if mm is not None and not positive_number(mm):
                            raise ValueError(f"dimensions.{dim}.mm: expected one positive finite number")
                        if mm is not None and EXPLICIT_RANGE.fullmatch(raw.strip()):
                            raise ValueError(f"dimensions.{dim}: leave mm empty for a published range")
                        src = url(spec) if spec.get("source_url") is not None else obj["source_url"]
                        add("dimensions", {"record_id": key, "dimension": dim, "raw": raw,
                            "mm": mm, "source_url": src, "locator": spec.get("locator")}, spec, manifest, line)
                elif name == "assets":
                    options(obj, "kind", ("image", "pdf", "text", "document", "snapshot"))
                    options(obj, "status", ("saved", "link_only", "unavailable"))
                    if obj.get("original_url") is not None:
                        url(obj, "original_url")
                    path = None
                    if obj.get("path") is not None:
                        path = safe_path(field(obj, "path"), root)
                    for dim in ("width_px", "height_px"):
                        n = obj.get(dim)
                        if n is not None and (type(n) != int or not 0 < n <= 2**63-1):
                            raise ValueError(f"{dim}: expected a positive integer")
                    if obj["status"] == "saved":
                        h = field(obj, "sha256")
                        if not re.fullmatch(r"[0-9a-fA-F]{64}", h):
                            raise ValueError("sha256: expected 64 hexadecimal characters")
                        if path is None or not path.is_file():
                            raise ValueError(f"missing local saved asset {obj.get('path')!r}")
                        loc = path.resolve()
                        if loc not in hashes:
                            hashes[loc] = digest(loc)
                        if hashes[loc] != h.lower():
                            raise ValueError(f"SHA-256 mismatch for {obj['path']}")
                elif name == "links":
                    options(obj, "scope", ("exact", "family", "source"))
                    if obj["record_id"] not in seen["records"] or obj["asset_id"] not in seen["assets"]:
                        raise ValueError("link refers to an unknown record_id or asset_id")
                else:
                    field(obj, "scope")
                    options(obj, "status", ("complete", "partial", "unavailable", "lead"))
                add(name, data, obj, manifest, line)
            except (ValueError, OSError, OverflowError) as error:
                raise ValueError(f"{manifest}:{line}: {error}") from error
    return tables


def summary_for(tables):
    def count_by(table, key):
        return dict(sorted(collections.Counter(row[key] for row in tables[table]).items()))
    kinds = count_by("records", "kind")
    registrations = kinds.get("registration", 0)
    social = kinds.get("social", 0)
    statuses = count_by("assets", "status")
    return {"records": len(tables["records"]), "model_observations": len(tables["records"]) - registrations - social,
            "registrations": registrations, "social": social, "distinct_names": len({n["name"] for n in tables["names"]}),
            "distinct_primary_names": len({n["name"] for n in tables["names"] if n["name_type"] == "primary"}),
            "assets": len(tables["assets"]), "saved_assets": statuses.get("saved", 0),
            "links": len(tables["links"]), "coverage": len(tables["coverage"]), "dimensions": len(tables["dimensions"]),
            "by_record_kind": kinds, "by_asset_kind": count_by("assets", "kind"), "by_asset_status": statuses,
            "by_coverage_status": count_by("coverage", "status")}


def write_sqlite(path, tables, meta, summary):
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        for table, columns in COLUMNS.items():
            terms = []
            for col in columns:
                sql_type = "REAL" if col == "mm" else "INTEGER" if col in ("source_line", "width_px", "height_px") else "TEXT"
                term = f'"{col}" {sql_type}'
                if col == "record_id":
                    term += " NOT NULL REFERENCES records(id)"
                if col == "asset_id":
                    term += " NOT NULL REFERENCES assets(id)"
                terms.append(term)
            terms.append("PRIMARY KEY (" + PRIMARY[table] + ")")
            db.execute(f"CREATE TABLE {table} ({', '.join(terms)})")
            places = ", ".join("?" for _ in columns)
            db.executemany(f"INSERT INTO {table} VALUES ({places})", (tuple(row.values()) for row in tables[table]))
            for i, cols in enumerate(INDICES[table]):
                db.execute(f"CREATE INDEX ix_{table}_{i} ON {table} ({cols})")
        for table, data in (("meta", meta), ("summary", summary)):
            db.execute(f"CREATE TABLE {table} (key TEXT PRIMARY KEY, value_json TEXT NOT NULL)")
            db.executemany(f"INSERT INTO {table} VALUES (?, ?)", ((key, encode(value)) for key, value in data.items()))
        if db.execute("PRAGMA foreign_key_check").fetchone() or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("SQLite integrity or foreign-key check failed")
        db.commit()
    finally:
        db.close()


def csv_cell(value):
    if isinstance(value, str) and (value[:1] in ("\t", "\n", "\r") or value.lstrip()[:1] in ("=", "+", "-", "@")):
        return "'" + value
    return value


def generate(staging, inputs, tables, summary):
    data = staging / "data"
    data.mkdir()
    for table, columns in COLUMNS.items():
        with (data / (table + ".csv")).open("w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(columns)
            writer.writerows([csv_cell(row[c]) for c in columns] for row in tables[table])
    write_sqlite(data / "archive.sqlite", tables, inputs["meta"], summary)
    (data / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    payload = {"meta": inputs["meta"], **{n: [obj for _, obj in inputs[n]] for n in MANIFESTS}, "summary": summary}
    encoded = encode(payload).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    # A JavaScript object literal treats __proto__ specially; JSON.parse retains it as an ordinary key.
    if '"__proto__":' in encoded:
        encoded = "JSON.parse(" + json.dumps(encoded, ensure_ascii=True) + ")"
    (data / "catalog.js").write_text("window.VEHICLE_ARCHIVE = " + encoded + ";\n", encoding="utf-8")
    shutil.copyfile(SKILL / "assets/reader.html", staging / "index.html")


@contextlib.contextmanager
def build_lock(root):
    lock = root / LOCK
    if lock.is_symlink() or (lock.exists() and not lock.is_file()):
        raise ValueError(f"{LOCK}: reserved lock path is occupied")
    with lock.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def publish(root, staging):
    ledger = root / LEDGER
    known = {}
    if ledger.is_symlink() or (ledger.exists() and not ledger.is_file()):
        raise ValueError(f"{LEDGER}: reserved ownership path is occupied")
    if ledger.exists():
        prev = decode(ledger.read_text(encoding="utf-8"))
        known = prev.get("outputs")
        if prev.get("format") != OWNER or not isinstance(known, dict) or not all(
                name in OUTPUTS and isinstance(vals, list) and all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) for v in vals)
                for name, vals in known.items()):
            raise ValueError(f"{LEDGER}: unrecognized ownership metadata; preserve or relocate this file")
    wanted = {name: digest(staging / name) for name in OUTPUTS}
    changes = []
    accepted = {}
    for name, new in wanted.items():
        dest = root / name
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise ValueError(f"{name}: output collides with a directory or symbolic link")
        old = digest(dest) if dest.exists() else None
        if old is not None and old != new and old not in known.get(name, []):
            raise ValueError(f"{name}: existing file is user-owned or locally edited; move it before rebuilding")
        accepted[name] = sorted({x for x in (old, new) if x is not None})
        if old != new:
            changes.append(name)

    def write_ledger(states):
        newfile = staging / "ownership.json"
        newfile.write_text(encode({"format": OWNER, "outputs": states}) + "\n", encoding="utf-8")
        os.replace(newfile, ledger)

    # Register both states before replacing any outputs so interrupted builds can be retried.
    write_ledger(accepted)
    for name in changes:
        os.replace(staging / name, root / name)
    write_ledger({name: [h] for name, h in wanted.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="directory containing archive.json and records.jsonl")
    root = parser.parse_args().archive.resolve()
    try:
        if not root.is_dir():
            raise ValueError(f"{root}: expected an existing archive directory")
        data = root / "data"
        if data.is_symlink() or (data.exists() and not data.is_dir()):
            raise ValueError("data: output directory is occupied or a symbolic link")
        if not (SKILL / "assets/reader.html").is_file():
            raise ValueError("skill installation is missing assets/reader.html")
        data.mkdir(exist_ok=True)
        with build_lock(root), tempfile.TemporaryDirectory(prefix=".vehicle-archive-stage-", dir=root) as tmp:
            inputs = read_manifests(root)
            tables = build_rows(inputs, root)
            summary = summary_for(tables)
            staging = Path(tmp)
            generate(staging, inputs, tables, summary)
            publish(root, staging)
        print(encode(summary))
    except (OSError, ValueError, OverflowError, RuntimeError, sqlite3.Error) as error:
        parser.exit(1, f"build_archive: {error}\n")


if __name__ == "__main__":
    main()
