#!/usr/bin/env python3
"""Audit the editable manifests, local evidence and generated catalog without network access."""

import argparse
import codecs
import csv
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, unquote, urlsplit
import xml.etree.ElementTree as ET


MANIFESTS = ("records", "assets", "links", "coverage")
COLUMNS = {
    "records": "id kind name source_url publisher market period family generation chassis description aliases_json field_sources_json manifest source_line raw_json",
    "names": "record_id name_type name source_url manifest source_line",
    "dimensions": "record_id dimension raw mm source_url locator manifest source_line raw_json",
    "assets": "id kind status path sha256 title source_url original_url credit rights width_px height_px manifest source_line raw_json",
    "links": "record_id asset_id scope note manifest source_line raw_json",
    "coverage": "scope source_url status note manifest source_line raw_json",
}
KEYS = {
    "records": ("id",), "names": ("record_id", "name"), "dimensions": ("record_id", "dimension"),
    "assets": ("id",), "links": ("record_id", "asset_id", "scope"), "coverage": ("source_line",),
}
EXPECTED_FKS = {"names": {("record_id", "records", "id")}, "dimensions": {("record_id", "records", "id")},
                "links": {("record_id", "records", "id"), ("asset_id", "assets", "id")}}
TEXT_EXT = {".txt", ".md", ".json", ".jsonl", ".csv", ".html", ".htm", ".xml", ".tsv", ".yaml", ".yml"}
RAW_UNIT = re.compile(r'\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)\s*(mm|cm|m|in(?:ch(?:es)?)?|″|")\s*', re.I)
UNIT = {"mm": 1, "cm": 10, "m": 1000, "in": 25.4, "inch": 25.4, "inches": 25.4, "″": 25.4, '"': 25.4}


def value_present(value):
    return value is not None and value != ""


def http(value):
    if not isinstance(value, str) or re.search(r"[\s\x00-\x1f\x7f]", value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme.lower() in {"http", "https"} and bool(parsed.hostname)
    except ValueError:
        return False


def as_path(root, relative):
    if not isinstance(relative, str) or not relative or re.search(r"[\x00-\x1f\x7f]", relative) or "\\" in relative:
        raise ValueError("expected a nonempty, portable, relative path")
    path = Path(relative)
    if path.is_absolute() or PureWindowsPath(relative).drive or ".." in path.parts:
        raise ValueError("absolute paths and parent traversal are not archive-relative")
    try:
        (root / path).resolve().relative_to(root)
    except (OSError, ValueError, RuntimeError) as exc:
        raise ValueError("path or symlink resolves outside the archive or cannot be resolved") from exc
    return root / path


def parse_json(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"duplicate JSON key {key!r}")
            result[key] = value
        return result
    def bad_number(value):
        raise ValueError(f"invalid JSON number {value}")
    def finite_float(value):
        n = float(value)
        if not math.isfinite(n):
            raise ValueError("JSON number overflows supported numeric range")
        return n
    return json.loads(text, object_pairs_hook=pairs, parse_constant=bad_number, parse_float=finite_float)


class Audit:
    def __init__(self):
        self.counts = {level: Counter() for level in ("error", "incomplete", "warning")}
        self.examples = {level: [] for level in self.counts}
        self.stats = {}

    def issue(self, level, code, where, detail):
        self.counts[level][code] += 1
        if len(self.examples[level]) < 150:
            self.examples[level].append({"check": code, "where": str(where), "detail": str(detail)[:500]})

    def error(self, code, where, detail):
        self.issue("error", code, where, detail)

    def incomplete(self, code, where, detail):
        self.issue("incomplete", code, where, detail)

    def warning(self, code, where, detail):
        self.issue("warning", code, where, detail)

    def report(self):
        status = "failed" if self.counts["error"] else "incomplete" if self.counts["incomplete"] else "passed"
        return {"status": status, "ok": status == "passed", "checked_at_utc": datetime.now(timezone.utc).isoformat(),
                "checks": self.stats, "issue_counts": self.counts, "issues": self.examples,
                "example_limit_per_level": 150}


def read_manifests(root, audit):
    meta = {}
    try:
        meta = parse_json(as_path(root, "archive.json").read_text(encoding="utf-8-sig"))
        if not isinstance(meta, dict):
            raise ValueError("expected a JSON object")
        for name in ("brand", "date", "scope"):
            if not isinstance(meta.get(name), str) or not meta[name].strip():
                audit.error("required_field", "archive.json", name)
    except (OSError, ValueError) as exc:
        audit.error("metadata", "archive.json", exc)
        meta = {}
    source = {}
    for name in MANIFESTS:
        filename = name + ".jsonl"
        rows = source[name] = []
        try:
            path = as_path(root, filename)
            if name != "records" and not path.exists():
                continue
            with path.open(encoding="utf-8-sig") as file:
                for line, text in enumerate(file, 1):
                    if not text.strip():
                        continue
                    try:
                        row = parse_json(text)
                        if not isinstance(row, dict):
                            raise ValueError("expected a JSON object")
                        rows.append((line, row))
                    except ValueError as exc:
                        audit.error("manifest_json", f"{filename}:{line}", exc)
        except (OSError, ValueError) as exc:
            audit.error("manifest_file", filename, exc)
    audit.stats["manifest_rows"] = {k: len(v) for k, v in source.items()}
    return meta, source


def provenance_urls(value, where, audit):
    if isinstance(value, list):
        for i, member in enumerate(value):
            provenance_urls(member, f"{where}[{i}]", audit)
    elif isinstance(value, dict):
        for key, item in value.items():
            if key in {"url", "source_url", "original_url"} and value_present(item) and not http(item):
                audit.error("provenance_url", where, f"{key} is not an absolute HTTP(S) URL: {item!r}")
            elif isinstance(item, (dict, list)):
                provenance_urls(item, f"{where}.{key}", audit)
            elif isinstance(item, str) and re.match(r"^\w+://", item) and not http(item):
                audit.error("provenance_url", where, f"invalid source URL: {item!r}")


def dimension_checks(key, dim, where, audit):
    if not isinstance(dim, dict):
        audit.error("dimension", where, "expected an object with a raw value")
        return
    if not isinstance(dim.get("raw"), str) or not dim["raw"].strip():
        audit.error("dimension_raw", where, "supply the reported value and unit")
    if value_present(dim.get("source_url")) and not http(dim["source_url"]):
        audit.error("dimension_source", where, "invalid source_url")
    mm = dim.get("mm")
    if not value_present(mm):
        return
    if isinstance(mm, bool) or not isinstance(mm, (int, float)) or abs(mm) > sys.float_info.max:
        audit.error("dimension_mm", where, "mm must be a finite JSON number when supplied")
        return
    if mm <= 0:
        audit.error("dimension_mm", where, f"nonpositive vehicle dimension: {mm}")
    raw = str(dim.get("raw", ""))
    if re.fullmatch(r"\s*[0-9][0-9,.]*\s*(?:[-–—~～]|to)\s*[0-9][0-9,.]*\s*(?:mm|cm|m|in|inches)\s*", raw, re.I):
        audit.error("dimension_range", where, f"single mm value {mm} supplied for a reported range {raw!r}")
    match = RAW_UNIT.fullmatch(raw)
    if match:
        expected = float(match[1].replace(",", "")) * UNIT[match[2].lower()]
        if abs(expected - mm) > 0.5000001:
            audit.error("dimension_conversion", where, f"raw implies {expected:g} mm; stored {mm:g} mm")


def lookup_key(table, row):
    return tuple(str(row[k]) for k in KEYS[table])


def source_tables(source, audit):
    expected = {k: {} for k in COLUMNS}
    def add(table, item, where):
        key = lookup_key(table, item)
        if key in expected[table]:
            audit.error("duplicate_identity", where, f"{table} {key!r}")
        expected[table][key] = item
    for table, rows in source.items():
        required = {"records": ("id", "kind", "name", "source_url"),
                    "assets": ("id", "kind", "status", "source_url"),
                    "links": ("record_id", "asset_id", "scope"),
                    "coverage": ("scope", "source_url", "status",)}[table]
        for line, raw in rows:
            manifest = table + ".jsonl"
            where = f"{manifest}:{line}"
            missing = [k for k in required if not isinstance(raw.get(k), str) or not raw[k].strip()]
            if missing:
                audit.error("required_field", where, ", ".join(missing))
                continue
            for key in ("source_url", "original_url"):
                if value_present(raw.get(key)) and not http(raw[key]):
                    audit.error("url", where, f"invalid {key}: {raw[key]!r}")
            base = {"manifest": manifest, "source_line": line}
            item = {**raw, **base, "raw_json": raw}
            for ident in (("record_id", "asset_id") if table == "links" else ("id",) if table in {"records","assets"} else ()):
                if raw[ident] != raw[ident].strip() or re.search(r"[\x00-\x1f\x7f]", raw[ident]):
                    audit.error("identifier", where, f"invalid whitespace or control characters in {ident}")
            if table == "records":
                aliases = raw["aliases"] if raw.get("aliases") is not None else []
                fields = raw["field_sources"] if raw.get("field_sources") is not None else {}
                item.update(aliases_json=raw.get("aliases"), field_sources_json=raw.get("field_sources"))
                if not isinstance(aliases, list) or any(not isinstance(a, str) or not a.strip() for a in aliases):
                    audit.error("aliases", where, "aliases must contain nonempty strings")
                    aliases = []
                if not isinstance(fields, dict):
                    audit.error("field_sources", where, "expected a mapping")
                provenance_urls(fields, where + " field_sources", audit)
                if raw["kind"] not in {"registration", "social"}:
                    for name in dict.fromkeys([raw["name"], *aliases]):
                        add("names", {**base, "record_id": raw["id"], "name": name,
                            "name_type": "primary" if name == raw["name"] else "alias",
                            "source_url": raw["source_url"]}, where)
                dims = raw["dimensions"] if raw.get("dimensions") is not None else {}
                if not isinstance(dims, dict):
                    audit.error("dimensions", where, "expected a mapping")
                    dims = {}
                for label, dim in dims.items():
                    if not label.strip():
                        audit.error("dimension_name", where, "empty dimension key")
                    dimension_checks(label, dim, where + " " + label, audit)
                    if isinstance(dim, dict):
                        add("dimensions", {**base, **dim, "record_id": raw["id"], "dimension": label,
                            "source_url": dim.get("source_url") or raw["source_url"], "raw_json": dim}, where)
            elif table == "assets":
                if raw["kind"] not in {"image", "pdf", "text", "document", "snapshot"}:
                    audit.error("asset_kind", where, raw["kind"])
                if raw["status"] not in {"saved", "link_only", "unavailable"}:
                    audit.error("asset_status", where, raw["status"])
            elif table == "links" and raw["scope"] not in {"exact", "family", "source"}:
                audit.error("link_scope", where, raw["scope"])
            elif table == "coverage" and raw["status"] not in {"complete", "partial", "unavailable", "lead"}:
                audit.error("coverage_status", where, raw["status"])
            add(table, item, where)
    for item in expected["links"].values():
        for ref, table in (("record_id", "records"), ("asset_id", "assets")):
            if (item[ref],) not in expected[table]:
                audit.error("dangling_link", f"links.jsonl:{item['source_line']}", f"unknown {ref} {item[ref]!r}")
    audit.stats["source_links_by_scope"] = dict(Counter(item["scope"] for item in expected["links"].values()))
    return expected


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def svg_size(path):
    svg = ET.parse(path).getroot()
    if svg.tag not in {"svg", "{http://www.w3.org/2000/svg}svg"}:
        raise ValueError("XML root is not SVG")
    def pixels(name):
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:px)?", svg.get(name, ""))
        return float(match[1]) if match else None
    return pixels("width"), pixels("height")


def read_image(path, audit):
    try:
        if path.suffix.lower() == ".svg":
            return svg_size(path)
        try:
            from PIL import Image
        except ImportError:
            audit.incomplete("image_decoder", path.name, f"run with a Python runtime containing Pillow ({sys.executable} -m pip install Pillow)")
            return None
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            size = im.size
            for index in range(getattr(im, "n_frames", 1)):
                im.seek(index)
                im.load()
            return size
    except Exception as exc:
        audit.error("image_decode", path.name, exc)
        return None


def pdf_pages(path, pdfinfo, audit):
    if not pdfinfo:
        audit.incomplete("pdf_decoder", path.name, "install Poppler pdfinfo and rerun to check the local PDF")
        return None
    try:
        proc = subprocess.run([pdfinfo, str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              encoding="utf-8", errors="replace", timeout=40, env={**os.environ, "LC_ALL": "C"})
        pages = re.search(r"^Pages:\s*([1-9][0-9]*)\s*$", proc.stdout, re.M)
        if proc.returncode or not pages:
            raise ValueError(proc.stderr.strip() or "pdfinfo returned no positive page count")
        return int(pages[1])
    except subprocess.TimeoutExpired:
        audit.incomplete("pdf_timeout", path.name, "pdfinfo timed out after 40 seconds")
    except (OSError, ValueError) as exc:
        audit.error("pdf_parse", path.name, exc)
    return None


def check_pdf_reference(page, where, ident, assets, pdfs_by_id, audit):
    if type(page) is not int or page < 1:
        audit.error("pdf_page_type", where, f"pdf_page must be a positive 1-based integer, found {page!r}")
        return False
    target = assets[ident]
    if target.get("status") != "saved":
        audit.error("pdf_page_target", where, f"physical page reference requires a saved PDF; status is {target.get('status')!r}")
    elif ident in pdfs_by_id:
        pages = pdfs_by_id[ident]
        if pages is not None:
            if page <= pages:
                return True
            audit.error("pdf_page_bounds", where, f"physical page {page} exceeds the {pages} pages in {target.get('path')!r}")
    elif target.get("kind") != "pdf" and not str(target.get("path", "")).lower().endswith(".pdf"):
        audit.error("pdf_page_target", where, f"physical page reference points to non-PDF {target.get('path')!r}")
    return False


def direct_pdf_urls(asset):
    urls = set()
    for key in ("original_url", "source_url"):
        value = asset.get(key)
        if http(value):
            base = value.partition("#")[0]
            if key == "original_url" or unquote(urlsplit(base).path).lower().endswith(".pdf"):
                urls.add(base)
    return urls


def audit_pdf_references(source, pdfs_by_id, stats, audit):
    assets = {row["id"]: row for _, row in source["assets"] if isinstance(row.get("id"), str)}
    linked = defaultdict(set)
    url_targets = defaultdict(set)
    asset_urls = {ident: direct_pdf_urls(assets[ident]) for ident in pdfs_by_id}
    for line, link in source["links"]:
        record, ident = link.get("record_id"), link.get("asset_id")
        if not isinstance(record, str) or not isinstance(ident, str) or ident not in assets:
            continue  # The manifest's foreign-key check reports an unknown relation.
        linked[record].add(ident)
        for url in asset_urls.get(ident, ()):
            url_targets[record, url].add(ident)
        page = link.get("pdf_page")
        if page is not None and check_pdf_reference(page, f"links.jsonl:{line} ({record} → {ident})", ident, assets, pdfs_by_id, audit):
            stats["pdf_page_links_verified"] += 1

    for line, record in source["records"]:
        dims, record_id = record.get("dimensions"), record.get("id")
        if not isinstance(dims, dict) or not isinstance(record_id, str):
            continue
        for key, spec in dims.items():
            if not isinstance(spec, dict):
                continue
            where = f"records.jsonl:{line} ({record_id}) dimensions.{key}"
            ident, page = spec.get("asset_id"), spec.get("pdf_page")
            if ident is not None:
                if not isinstance(ident, str) or ident not in assets:
                    audit.error("dimension_pdf_asset", where, f"unknown or invalid asset_id {ident!r}")
                    continue
                if ident not in linked[record_id]:
                    audit.error("dimension_pdf_relation", where, f"add the record-to-asset relation ({record_id!r}, {ident!r}) in links.jsonl")
                    continue

            url = spec.get("source_url")
            base, _, fragment = url.partition("#") if http(url) else ("", "", "")
            parts = parse_qs(fragment, keep_blank_values=True).get("page", [])
            digits = parts[0] if len(parts) == 1 and re.fullmatch(r"[0-9]+", parts[0]) else ""
            fragment_page = int(digits) if digits and len(digits) <= 18 else None

            if ident is not None and page is not None:
                if parts and type(page) is int and fragment_page != page:
                    audit.error("dimension_pdf_page_conflict", where, f"pdf_page {page!r} conflicts with the source URL's page parameter {parts!r}")
                    continue
                if check_pdf_reference(page, where, ident, assets, pdfs_by_id, audit):
                    stats["dimension_pdf_pages_explicit_verified"] += 1
                continue

            # An asset can cite a photo, technical drawing or whole manual without claiming a PDF page.
            candidates = url_targets.get((record_id, base), set())
            if len(candidates) != 1 or not digits:
                continue
            match = next(iter(candidates))
            if ident is not None and ident != match:
                audit.error("dimension_pdf_asset_conflict", where, f"asset_id {ident!r} conflicts with the URL-matched PDF {match!r}")
                continue
            if fragment_page is None:
                audit.error("pdf_page_bounds", where, "source URL specifies a physical page outside the supported integer range")
                continue
            if page is not None and (type(page) is not int or page != fragment_page):
                audit.error("dimension_pdf_page_conflict", where, f"pdf_page {page!r} conflicts with the direct source URL's page {fragment_page}")
                continue
            if check_pdf_reference(fragment_page, where, match, assets, pdfs_by_id, audit):
                stats["dimension_pdf_pages_url_verified"] += 1


def inspect_assets(root, source, audit):
    referenced = set()
    cache = {}
    pdfinfo = shutil.which("pdfinfo")
    pdfs_by_id = {}
    stats = Counter()
    for line, item in source["assets"]:
        where = f"assets.jsonl:{line} ({item.get('id', '?')})"
        if item.get("status") != "saved":
            if value_present(item.get("path")):
                try:
                    as_path(root, item["path"])
                except ValueError as exc:
                    audit.error("asset_path", where, exc)
                audit.warning("unsaved_path", where, "confirm status; only saved assets count as local files")
            continue
        try:
            path = as_path(root, item.get("path"))
            referenced.add(path.resolve())
            if not path.is_file() or not path.stat().st_size:
                raise ValueError("missing, empty or nonregular file")
            resolved = path.resolve()
            if resolved not in cache:
                with path.open("rb") as file:
                    header = file.read(1024)
                cache[resolved] = {"sha256": file_sha256(path), "header": header}
            tested = cache[resolved]
            sha = item.get("sha256")
            if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", sha) or sha.lower() != tested["sha256"]:
                audit.error("asset_sha256", where, f"{item.get('path')} actual {tested['sha256']}, listed {sha!r}")
            kind = item.get("kind")
            if kind == "image":
                if "size" not in tested:
                    tested["size"] = read_image(path, audit)
                    if tested["size"] is not None:
                        stats["images_decoded"] += 1
                        stats["svg_vectors_parsed" if path.suffix.lower() == ".svg" else "raster_images_decoded"] += 1
                for n, field in enumerate(("width_px", "height_px")):
                    declared = item.get(field)
                    if not value_present(declared):
                        continue
                    if isinstance(declared, bool) or not isinstance(declared, int) or declared <= 0:
                        audit.error("image_pixels", where, f"{field} must be a positive integer")
                    elif tested["size"] is not None:
                        actual = tested["size"][n]
                        if actual is None:
                            audit.incomplete("image_pixels", where, f"{field} has no intrinsic pixel measure in this vector file")
                        elif actual != declared:
                            audit.error("image_pixels", where, f"{field} actual {actual}, listed {declared}")
            if kind == "pdf" or path.suffix.lower() == ".pdf" or tested["header"].lstrip(b"\x00 \t\r\n").startswith(b"%PDF-"):
                if "pages" not in tested:
                    tested["pages"] = pdf_pages(path, pdfinfo, audit)
                    stats["pdfs_parsed"] += int(tested["pages"] is not None)
                if isinstance(item.get("id"), str):
                    pdfs_by_id[item["id"]] = tested["pages"]
            if kind == "text" or path.suffix.lower() in TEXT_EXT:
                extras = item.get("extras") if isinstance(item.get("extras"), dict) else {}
                encoding = item.get("encoding") or extras.get("encoding") or "utf-8-sig"
                key = ("text", str(encoding))
                if key not in tested:
                    decoder = codecs.getincrementaldecoder(encoding)("strict")
                    with path.open("rb") as file:
                        for chunk in iter(lambda: file.read(65536), b""):
                            if "\x00" in decoder.decode(chunk):
                                raise ValueError("decoded text contains NUL; check file type or declared encoding")
                        decoder.decode(b"", final=True)
                    tested[key] = True
                    stats["texts_decoded"] += 1
        except (OSError, ValueError, LookupError, TypeError, RuntimeError) as exc:
            audit.error("asset_file", where, f"{item.get('path')!r}: {exc}")
    audit_pdf_references(source, pdfs_by_id, stats, audit)
    for directory in ("media", "documents", "texts", "raw"):
        try:
            path = as_path(root, directory)
            if not path.exists():
                continue
            if not path.is_dir():
                raise ValueError("expected a directory")
            for f in path.rglob("*"):
                if f.name in {".DS_Store", "Thumbs.db", ".gitkeep"}:
                    continue
                rel = f.relative_to(root)
                as_path(root, str(rel))
                if f.is_symlink() and not f.exists():
                    audit.error("dangling_file", rel, "broken symlink")
                elif f.is_file() and f.resolve() not in referenced:
                    if directory == "raw" or re.search(r"^(readme|licen[cs]e|attribution|sources?|manifest|metadata)([._-]|$)", f.name, re.I):
                        audit.warning("unindexed_supporting_file", rel, "review whether this evidence, manifest or sidecar needs an asset row")
                    else:
                        audit.error("orphan_asset_file", rel, "add a saved asset row or relocate this untracked file")
        except (OSError, ValueError, RuntimeError) as exc:
            audit.error("asset_directory", directory, exc)
    stats["unique_files_hashed"] = len(cache)
    audit.stats["local_files"] = dict(stats)


def csv_text(value):
    if isinstance(value, str) and (value.startswith(("\t", "\n", "\r")) or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + value
    return str(value)


def same_json(left, right):
    # JSON booleans and integers compare equal in Python. Preserve their source types.
    return json.dumps(left, sort_keys=True, ensure_ascii=True) == json.dumps(right, sort_keys=True, ensure_ascii=True)


def compare_cell(actual, value, column, csv_file):
    if value is None:
        return actual == ("" if csv_file else None)
    if column.endswith("_json") or isinstance(value, (list, dict, bool)):
        try:
            return same_json(parse_json(actual), value)
        except (TypeError, ValueError):
            return False
    if csv_file:
        return actual == csv_text(value)
    if column in {"source_line", "width_px", "height_px", "mm"}:
        return actual == value
    return actual == str(value)


def check_rows(table, reader, expected, audit, csv_file):
    where = f"data/{table}.csv" if csv_file else f"data/archive.sqlite:{table}"
    columns = COLUMNS[table].split()
    seen = set()
    count = 0
    rendered = defaultdict(list)
    if csv_file:
        for identity, item in expected.items():
            shown = tuple(csv_text(item[c]) for c in KEYS[table])
            rendered[(str(item["source_line"]), shown)].append(identity)
    for index, row in enumerate(reader, 1):
        count += 1
        if csv_file and (None in row or any(v is None for v in row.values())):
            audit.error("csv_width", where, f"row {index} has a different number of cells than its header")
            continue
        key = lookup_key(table, row)
        if csv_file:
            matches = rendered.get((row["source_line"], key), [])
            if matches:
                unseen = [m for m in matches if m not in seen]
                # A literal '=Name and a formula-like =Name may render as identical CSV text.
                key = (unseen or matches)[0]
                if len(matches) > 1:
                    for candidate in unseen:
                        if all(compare_cell(row[c], expected[candidate].get(c), c, True) for c in columns):
                            key = candidate
                            break
        if key in seen:
            audit.error("export_duplicate", where, f"row {index}, duplicate {key!r}")
        seen.add(key)
        if key not in expected:
            audit.error("export_extra", where, f"row {index}, unknown identity {key!r}")
            continue
        want = expected[key]
        mismatches = [c for c in columns if not compare_cell(row[c], want.get(c), c, csv_file)]
        if mismatches:
            audit.error("export_values", where, f"row {index} {key!r}, mismatch in {', '.join(mismatches)}; compare {want.get('manifest')}:{want.get('source_line')}")
    missing = expected.keys() - seen
    if missing:
        audit.error("export_missing", where, f"{len(missing)} missing rows, for example {next(iter(missing))!r}")
    return count


def expected_summary(expected):
    def counts(table, field):
        return dict(Counter(r[field] for r in expected[table].values()))
    kinds = counts("records", "kind")
    statuses = counts("assets", "status")
    registrations, social = kinds.get("registration", 0), kinds.get("social", 0)
    names = expected["names"].values()
    return {**{k: len(expected[k]) for k in ("records", "assets", "links", "coverage", "dimensions")},
            "model_observations": len(expected["records"]) - registrations - social, "registrations": registrations,
            "social": social, "distinct_names": len({r["name"] for r in names}),
            "distinct_primary_names": len({r["name"] for r in names if r["name_type"] == "primary"}),
            "saved_assets": statuses.get("saved", 0), "by_record_kind": kinds, "by_asset_kind": counts("assets", "kind"),
            "by_asset_status": statuses, "by_coverage_status": counts("coverage", "status")}


def audit_exports(root, expected, meta, summary, audit):
    # csv.DictReader's 128 KiB field limit is frequently exceeded by genuine government observations.
    limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limit)
            break
        except OverflowError:
            limit //= 10
    counts = {}
    for table in COLUMNS:
        filename = f"data/{table}.csv"
        try:
            with as_path(root, filename).open(encoding="utf-8-sig", newline="") as file:
                reader = csv.DictReader(file, strict=True)
                if reader.fieldnames != COLUMNS[table].split():
                    raise ValueError("missing, extra or out-of-order header columns")
                counts[table] = check_rows(table, reader, expected[table], audit, True)
        except (OSError, csv.Error, KeyError, ValueError, TypeError) as exc:
            audit.error("csv", filename, exc)
    audit.stats["csv_rows_compared"] = counts
    counts = {}
    filename = "data/archive.sqlite"
    try:
        path = as_path(root, filename)
        if not path.is_file():
            raise ValueError("missing catalog; run build_archive.py first")
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=1")
            integrity = [r[0] for r in db.execute("PRAGMA integrity_check")]
            if integrity != ["ok"]:
                audit.error("sqlite_integrity", filename, str(integrity[:10]))
            violations = db.execute("PRAGMA foreign_key_check").fetchall()
            for row in violations:
                audit.error("sqlite_foreign_key", filename, str(tuple(row)))
            audit.stats["sqlite_integrity"] = integrity[:10]
            audit.stats["sqlite_foreign_key_violations"] = len(violations)
            for table, columns in COLUMNS.items():
                structure = list(db.execute(f"PRAGMA table_info({table})"))
                if [r["name"] for r in structure] != columns.split():
                    audit.error("sqlite_columns", table, "missing, extra or out-of-order columns")
                    continue
                pks = tuple(r["name"] for r in sorted(structure, key=lambda x: x["pk"]) if r["pk"])
                if pks != KEYS[table]:
                    audit.error("sqlite_primary_key", table, f"expected {KEYS[table]!r}; found {pks!r}")
                fks = {(r["from"], r["table"], r["to"]) for r in db.execute(f"PRAGMA foreign_key_list({table})")}
                if fks != EXPECTED_FKS.get(table, set()):
                    audit.error("sqlite_foreign_key_schema", table, f"missing or unexpected constraints: {fks}")
                counts[table] = check_rows(table, db.execute(f"SELECT * FROM {table}"), expected[table], audit, False)
            for table, wanted in (("meta", meta), ("summary", summary)):
                content = {r[0]: parse_json(r[1]) for r in db.execute(f"SELECT key, value_json FROM {table}")}
                if not same_json(content, wanted):
                    audit.error("sqlite_metadata", table, "values differ from source manifests")
    except (sqlite3.Error, OSError, TypeError, KeyError, ValueError) as exc:
        audit.error("sqlite", filename, exc)
    audit.stats["sqlite_rows_compared"] = counts


class PageDependencies(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and a.get("src"):
            self.refs.append(a["src"])
        if tag == "link" and "stylesheet" in a.get("rel", "").lower().split() and a.get("href"):
            self.refs.append(a["href"])


def audit_reader(root, meta, source, summary, audit):
    try:
        if not same_json(parse_json(as_path(root, "data/summary.json").read_text(encoding="utf-8")), summary):
            audit.error("summary", "data/summary.json", "recompute counts from source manifests")
    except (ValueError, OSError) as exc:
        audit.error("summary", "data/summary.json", exc)
    try:
        text = as_path(root, "data/catalog.js").read_text(encoding="utf-8")
        assignment = re.fullmatch(r"\s*window\.VEHICLE_ARCHIVE\s*=\s*(.+?)\s*;\s*", text, re.S)
        if not assignment:
            raise ValueError("expected the offline catalog variable")
        raw = assignment[1]
        if raw.startswith("JSON.parse(") and raw.endswith(")"):
            raw = parse_json(raw[11:-1])
        catalog = parse_json(raw)
        if not isinstance(catalog, dict):
            raise ValueError("catalog payload must be an object")
        for key, want in (("meta", meta), ("summary", summary)):
            if not same_json(catalog.get(key), want):
                audit.error("catalog_metadata", "data/catalog.js", f"{key} differs from source manifests")
        for table in MANIFESTS:
            rows = catalog.get(table)
            if not isinstance(rows, list) or len(rows) != len(source[table]):
                audit.error("catalog_rows", "data/catalog.js", f"wrong type or row count for {table}")
                continue
            for obj, (line, original) in zip(rows, source[table]):
                if not same_json(obj, original):
                    audit.error("catalog_values", "data/catalog.js", f"differs from {table}.jsonl:{line}")
    except (OSError, TypeError, ValueError) as exc:
        audit.error("catalog_script", "data/catalog.js", exc)
    try:
        parser = PageDependencies()
        parser.feed(as_path(root, "index.html").read_text(encoding="utf-8-sig"))
        parser.close()
        internal = set()
        for ref in parser.refs:
            u = urlsplit(ref)
            if u.scheme or u.netloc:
                audit.warning("external_reader_dependency", "index.html", f"verify offline behavior with {ref!r}")
                continue
            path = as_path(root, unquote(u.path))
            internal.add(path.resolve())
            if not path.is_file():
                audit.error("reader_dependency", "index.html", f"missing {ref!r}")
        if (root / "data/catalog.js").resolve() not in internal:
            audit.error("reader_catalog", "index.html", "expected a local script reference to data/catalog.js")
    except (OSError, ValueError) as exc:
        audit.error("reader", "index.html", exc)
    # The builder's optional ledger also covers reader bytes that cannot be derived from the evidence manifests.
    try:
        ledger = as_path(root, "data/.vehicle-archive-build.json")
        if ledger.is_file():
            data = parse_json(ledger.read_text(encoding="utf-8"))
            outputs = data["outputs"]
            wanted = {"index.html", "data/catalog.js", "data/archive.sqlite", "data/summary.json",
                      *(f"data/{t}.csv" for t in COLUMNS)}
            if not isinstance(outputs, dict) or set(outputs) != wanted:
                raise ValueError("expected one ownership entry per generated output")
            for name in sorted(wanted):
                allowed = outputs[name]
                if not isinstance(allowed, list) or file_sha256(as_path(root, name)) not in allowed:
                    audit.error("generated_file_hash", name, "content differs from the last recorded build")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        audit.error("build_ledger", "data/.vehicle-archive-build.json", exc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="archive containing archive.json and records.jsonl")
    root = parser.parse_args().archive.resolve()
    audit = Audit()
    if not root.is_dir():
        parser.exit(1, f"verify_archive: archive directory does not exist: {root}\n")
    meta, source = read_manifests(root, audit)
    if not source["records"]:
        audit.error("empty_records", "records.jsonl", "at least one evidence record is required")
    expected = source_tables(source, audit)
    inspect_assets(root, source, audit)
    summary = expected_summary(expected)
    audit_exports(root, expected, meta, summary, audit)
    audit_reader(root, meta, source, summary, audit)
    report = audit.report()
    try:
        data = as_path(root, "data")
        if data.is_symlink():
            raise ValueError("data cannot be a symlink")
        data.mkdir(exist_ok=True)
        target = data / "verification.json"
        claimed = False
        for _, row in source["assets"]:
            try:
                path = as_path(root, row.get("path"))
            except ValueError:
                continue
            if path.resolve().as_posix().casefold() == target.as_posix().casefold():
                claimed = True
                break
        if target.is_symlink() or claimed:
            raise ValueError("report path is a symlink or claimed as a source asset; preserve it before verifying")
        if target.exists():
            prior = parse_json(target.read_text(encoding="utf-8"))
            if not isinstance(prior, dict) or not {"status", "checks", "issue_counts", "issues"} <= prior.keys():
                raise ValueError(f"{target} is occupied by an unrelated file; relocate it before verifying")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix=".verification-", suffix=".tmp",
                                         dir=data, delete=False) as output:
            tmp = Path(output.name)
            try:
                json.dump(report, output, ensure_ascii=True, indent=2)
                output.write("\n")
            except BaseException:
                tmp.unlink(missing_ok=True)
                raise
        try:
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"verify_archive: could not save verification report: {exc}\n")
    counts = {k: sum(v.values()) for k, v in audit.counts.items()}
    print(f"{report['status']} | errors={counts['error']}, incomplete={counts['incomplete']}, warnings={counts['warning']} | {target}")
    if not report["ok"]:
        for level in ("error", "incomplete"):
            for sample in audit.examples[level][:5]:
                print(f"  {sample['where']} [{sample['check']}] {sample['detail']}", file=sys.stderr)
    return {"passed": 0, "failed": 1, "incomplete": 2}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
