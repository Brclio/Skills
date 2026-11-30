#!/usr/bin/env python3
"""Extract exact make matches from a FuelEconomy.gov Find a Car vehicle-table snapshot."""

import argparse
from collections import Counter
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import zipfile

from public_io import public_get, write_rows


PAGE = "https://www.fueleconomy.gov/feg/download.shtml"
DOCS = "https://www.fueleconomy.gov/feg/ws/index.shtml"
CSV_URL = "https://www.fueleconomy.gov/feg/epadata/vehicles.csv"
ZIP_URL = CSV_URL + ".zip"
DETAIL = "https://www.fueleconomy.gov/feg/Find.do?action=sbs&id="
PUBLISHER = "FuelEconomy.gov (U.S. Department of Energy and U.S. Environmental Protection Agency)"
ADAPTER = "epa_configurations/1"
OUTPUTS = ("records.jsonl", "coverage.jsonl", "source.json")
STATE = ".epa-configurations-state.json"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def acquire(stage, local):
    source = stage / "input"
    metadata = {"adapter": ADAPTER, "publisher": PUBLISHER, "market": "United States",
                "dataset": "Find a Car vehicle table", "landing_page": PAGE, "documentation_url": DOCS}
    if local:
        if not local.is_file():
            raise ValueError(f"missing input file: {local}")
        shutil.copyfile(local, source)
        metadata.update(acquisition="supplied local snapshot", input_filename=local.name)
    else:
        with public_get(ZIP_URL) as response, source.open("wb") as out:
            shutil.copyfileobj(response, out)
            metadata.update(acquisition="official download", retrieved_at=now(), response_url=response.geturl())
            for header, key in (("Last-Modified", "http_last_modified"), ("ETag", "http_etag")):
                if response.headers.get(header):
                    metadata[key] = response.headers[header]
    is_zip = zipfile.is_zipfile(source)
    if not is_zip and (not local or local.suffix.lower() == ".zip"):
        raise ValueError("source does not contain a valid ZIP archive")
    file_hash = digest(source)
    metadata.update(dataset_url=ZIP_URL if is_zip else CSV_URL, source_sha256=file_hash,
                    source_size_bytes=source.stat().st_size, source_file="raw/" + file_hash + (".csv.zip" if is_zip else ".csv"))
    table = source
    if is_zip:
        with zipfile.ZipFile(source) as archive:
            targets = [m for m in archive.infolist() if m.filename == "vehicles.csv" and not m.is_dir()]
            if len(targets) != 1:
                raise ValueError("expected exactly one vehicles.csv member in the official ZIP")
            table = stage / "vehicles.csv"
            with archive.open(targets[0]) as inp, table.open("wb") as out:
                shutil.copyfileobj(inp, out)
            metadata["zip_member"] = targets[0].filename
    metadata.update(csv_sha256=digest(table) if is_zip else file_hash, processed_at=now())
    return source, table, metadata


def extract(table, metadata, makes):
    records = {}
    id_make = {}
    matched = Counter()
    years = set()
    total = 0
    with table.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        names = next(reader, [])
        if not {"id", "make", "model", "year"}.issubset(names) or len(names) != len(set(names)) or "" in names:
            raise ValueError("invalid CSV header: expected unique fields including id, make, model, year")
        previous_end = reader.line_num
        for values in reader:
            start = previous_end + 1
            previous_end = reader.line_num
            if not values:
                continue
            if len(values) != len(names):
                raise ValueError(f"CSV line {start}: expected {len(names)} fields, found {len(values)}")
            total += 1
            row = dict(zip(names, values))
            number, make, model, year = (row[key] for key in ("id", "make", "model", "year"))
            if not re.fullmatch("[1-9][0-9]*", number) or not re.fullmatch("[0-9]{4}", year) or not make or not model:
                raise ValueError(f"CSV line {start}: missing or invalid vehicle id, make, model or year")
            if number in id_make and id_make[number] != make:
                raise ValueError(f"CSV line {start}: vehicle id {number} occurs under multiple makes")
            id_make[number] = make
            years.add(int(year))
            if make not in makes:
                continue
            matched[make] += 1
            if number in records:
                old = records[number]
                if old["raw_fields"] != row:
                    raise ValueError(f"CSV lines {old['source_row_number']} and {start}: conflicting fields for vehicle id {number}")
                old.setdefault("duplicate_source_rows", []).append(
                    {"source_row_number": start, "source_end_line": reader.line_num, "source_data_record": total})
                continue
            records[number] = {
                "id": "us-fueleconomy-" + number, "kind": "government_configuration", "name": model,
                "make": make, "period": year, "model_year": int(year), "market": metadata["market"],
                "publisher": PUBLISHER, "source_url": DETAIL + number, "official_id": number,
                "dataset_url": metadata["dataset_url"], "source_file": metadata["source_file"],
                "source_sha256": metadata["source_sha256"], "csv_sha256": metadata["csv_sha256"],
                "processed_at": metadata["processed_at"], "source_row_number": start,
                "source_end_line": reader.line_num, "source_data_record": total, "raw_fields": row}
    metadata.update(csv_columns=names, rows_scanned=total, unique_ids_in_snapshot=len(id_make),
                    requested_makes=list(makes),
                    model_year_definition="U.S. model year in the official year column")
    if years:
        metadata["dataset_model_year_range"] = [min(years), max(years)]
    coverage = []
    counts = Counter(r["make"] for r in records.values())
    for make in makes:
        matched_years = [r["model_year"] for r in records.values() if r["make"] == make]
        row = {"scope": f"U.S. FuelEconomy.gov vehicle table; exact make = {make}", "make": make,
               "source_url": metadata["dataset_url"], "status": "complete", "market": metadata["market"],
               "processed_at": metadata["processed_at"], "dataset_sha256": metadata["source_sha256"],
               "dataset_rows_scanned": total, "matched_rows": matched[make], "unique_configurations": counts[make],
               "duplicate_matching_rows": matched[make] - counts[make],
               "note": "Full scan of the supplied U.S. snapshot for this exact make spelling. A vehicle ID identifies a rated configuration. Worldwide coverage requires other sources."}
        if matched_years:
            row["matched_model_year_range"] = [min(matched_years), max(matched_years)]
        else:
            row["note"] += " No matching rows occurred in this snapshot."
        if not total:
            row["status"] = "partial"
            row["note"] = "The supplied snapshot has headers and zero data rows. U.S. configuration coverage cannot be established from those headers."
        coverage.append(row)
    metadata.update(unique_matching_configurations=len(records), matching_rows=sum(matched.values()))
    return records.values(), coverage


@contextmanager
def locked(root):
    path = root / ".epa-configurations.lock"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"reserved lock path is occupied: {path}")
    with path.open("a+b") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        yield


def publish(root, stage, source, metadata):
    ledger = root / STATE
    if ledger.is_symlink() or (ledger.exists() and not ledger.is_file()):
        raise ValueError(f"reserved state path is occupied: {ledger}")
    old = {}
    if ledger.exists():
        state = json.loads(ledger.read_text(encoding="utf-8"))
        if not isinstance(state, dict) or state.get("adapter") != ADAPTER or not isinstance(state.get("outputs"), dict):
            raise ValueError(f"unrecognized {STATE}; use a separate output directory")
        old = state["outputs"]
    hashes = {name: digest(stage / name) for name in OUTPUTS}
    allowed = {}
    for name, new in hashes.items():
        dest = root / name
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise ValueError(f"refusing to replace {dest}")
        current = digest(dest) if dest.exists() else None
        if current and current not in old.get(name, []):
            raise ValueError(f"{dest} is user-owned or locally edited; choose a separate output directory")
        allowed[name] = sorted({h for h in (current, new) if h})
    raw = root / metadata["source_file"]
    if raw.parent.is_symlink() or (raw.parent.exists() and not raw.parent.is_dir()) or raw.is_symlink():
        raise ValueError(f"invalid local source destination {raw}")
    raw.parent.mkdir(exist_ok=True)
    if raw.exists():
        if not raw.is_file() or digest(raw) != metadata["source_sha256"]:
            raise ValueError(f"saved raw source was changed: {raw}")
    else:
        os.replace(source, raw)

    def save_state(accepted):
        path = stage / "state.json"
        write_json(path, {"adapter": ADAPTER, "outputs": accepted})
        os.replace(path, ledger)

    save_state(allowed)
    for name in OUTPUTS:
        os.replace(stage / name, root / name)
    save_state({name: [value] for name, value in hashes.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="standalone subset directory, separate from the archive root")
    parser.add_argument("--make", action="append", required=True, help="exact, case-sensitive make from the CSV; repeatable")
    sel = parser.add_mutually_exclusive_group(required=True)
    sel.add_argument("--input", type=Path, help="local official vehicles.csv or vehicles.csv.zip")
    sel.add_argument("--download", action="store_true", help="download the current official vehicles.csv.zip")
    args = parser.parse_args()
    if not all(make.strip() for make in args.make):
        parser.error("--make requires a nonempty spelling")
    makes = dict.fromkeys(args.make)
    out = args.output.resolve()
    try:
        out.mkdir(parents=True, exist_ok=True)
        with locked(out), tempfile.TemporaryDirectory(prefix=".epa-stage-", dir=out) as temp:
            stage = Path(temp)
            source, table, meta = acquire(stage, args.input)
            records, coverage = extract(table, meta, makes)
            write_rows(stage / "records.jsonl", records)
            write_rows(stage / "coverage.jsonl", coverage)
            write_json(stage / "source.json", meta)
            publish(out, stage, source, meta)
        print(json.dumps({"output": str(out), "source_sha256": meta["source_sha256"],
                          "unique_configurations_by_make": {r["make"]: r["unique_configurations"] for r in coverage}},
                         ensure_ascii=False))
    except (OSError, ValueError, csv.Error, zipfile.BadZipFile, RuntimeError) as error:
        parser.exit(1, f"epa_configurations: {error}\n")


if __name__ == "__main__":
    main()
