"""Join reviewed design findings to the archive and compute both reports' figures."""

import base64
from collections import Counter, defaultdict
from contextlib import closing
from io import BytesIO
import re
import sqlite3

from build_archive import decode, digest, field, read_manifests, safe_path, stable_id, url


def archive_inputs(root, research, legacy_db=None):
    if legacy_db is None:
        inputs = read_manifests(root)
        return (inputs["meta"], *([item for _, item in inputs[k]] for k in ("records", "assets", "links")))

    # Earlier archives kept model observations and registration aggregates in separate tables.
    db_path = safe_path(legacy_db, root)
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        records = []
        for row in db.execute("select * from models order by id"):
            r = dict(row)
            raw = decode(r.pop("source_data_json"))
            records.append({**r, "kind": r["category"] or r["collection"],
                            "period": r["year_or_period"], "source_url": r["specific_url"] or r["source_url"],
                            "source_fields": raw})
        assets = [dict(row) for row in db.execute(
            "select id, title, source_url, credit, license as rights, license_url, local_path as path, "
            "sha256, 'saved' as status, 'image' as kind from media")]
        links = [dict(row) for row in db.execute(
            "select model_id as record_id, media_id as asset_id, 'exact' as scope from model_media")]
        if db.execute("select 1 from sqlite_master where name='family_media'").fetchone():
            links.extend(dict(row) for row in db.execute(
                "select family_evidence_id as record_id, media_id as asset_id, 'family' as scope from family_media"))
    return research.get("archive_meta", {}), records, assets, links


def array(obj, key):
    if not isinstance(obj, dict):
        raise ValueError(f"{key}: expected a parent object")
    values = obj.get(key)
    if not isinstance(values, list):
        raise ValueError(f"{key}: expected an array")
    return values


def strings(obj, key):
    values = array(obj, key)
    if not all(isinstance(v, str) and v.strip() for v in values):
        raise ValueError(f"{key}: expected nonempty strings")
    return values


def indexed(items, key="id"):
    result = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError(f"{key}: expected a JSON object")
        ident = stable_id(item, key)
        if ident in result:
            raise ValueError(f"duplicate {key}: {ident}")
        result[ident] = item
    return result


def known_ids(obj, key, known, *, empty=False):
    ids = strings(obj, key)
    if (not ids and not empty) or len(set(ids)) != len(ids):
        raise ValueError(f"{key}: expected distinct referenced IDs" + (" or []" if empty else ""))
    missing = set(ids) - known.keys()
    if missing:
        raise ValueError(f"{key}: unknown ID {min(missing)}")
    return ids


def check_keywords(obj):
    words = strings(obj, "keywords")
    if len(words) not in (3, 4) or len(set(words)) != len(words) or any(
        not re.search(r"[\u3400-\u9fff]", w) for w in words
    ):
        raise ValueError("keywords: supply 3 or 4 distinct Chinese adjectives")


def percentages(counts, total):
    """Distribute rounding residuals in tenths of a percent, preserving the input order."""
    tenths = [n * 1000 // total for n in counts]
    order = sorted(range(len(counts)), key=lambda i: -(counts[i] * 1000 % total))
    for i in order[:1000 - sum(tenths)]:
        tenths[i] += 1
    return [n / 10 for n in tenths]


def picture(root, asset):
    from PIL import Image, ImageOps
    if asset.get("kind") != "image" or asset.get("status") != "saved":
        raise ValueError(f"{asset['id']}: expected a saved photograph")
    path = safe_path(field(asset, "path"), root)
    sha = digest(path)
    if sha != field(asset, "sha256").lower():
        raise ValueError(f"{asset['id']}: source image SHA-256 mismatch")
    with Image.open(path) as original:
        img = ImageOps.exif_transpose(original).convert("RGB")
        size = img.size
        img.thumbnail((1400, 1050), Image.Resampling.LANCZOS)
        buf = BytesIO()
        img.save(buf, "JPEG", quality=88)
    return sha, size, "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def measured(root, sample, asset, record, link_scopes):
    scopes = link_scopes[(record["id"], asset["id"])]
    scope = next((k for k in ("exact", "family") if k in scopes), None)
    if scope is None:
        # Independent captions may identify an image catalogued only at source or gallery level.
        field(sample, "identity_note")
        url(sample, "identity_source_url")
        scope = "corroborated"
    if scope == "family":
        field(sample, "identity_note")
    for key in ("view", "observation"):
        field(sample, key)
    grid = strings(sample, "grid")
    colours = indexed(array(sample, "colours"), "code")
    if not grid or not grid[0] or any(len(row) != len(grid[0]) for row in grid):
        raise ValueError("grid: expected a nonempty rectangular array of equal-length rows")
    for code, colour in colours.items():
        if not re.fullmatch("[A-Z]", code) or not re.fullmatch("#[0-9A-Fa-f]{6}", field(colour, "hex")):
            raise ValueError("colours: expected codes A–Z and six-digit hex swatches")
        field(colour, "name")
    counts = Counter("".join(grid))
    counts.pop(".", None)
    if not counts or set(counts) != colours.keys():
        raise ValueError("grid: each included colour must have a counted point and a colour definition")
    valid = sum(counts.values())
    pct = percentages([counts[code] for code in colours], valid)
    sha, size, image = picture(root, asset)
    if len(grid[0]) > size[0] or len(grid) > size[1]:
        raise ValueError("grid: grid dimensions exceed the source photo pixel dimensions")
    measured_colours = [dict(colour, count=counts[code], pct=p) for (code, colour), p in zip(colours.items(), pct)]
    return {**sample, "colours": measured_colours, "cols": len(grid[0]), "rows": len(grid), "valid": valid,
            "model": record["name"], "link_scope": scope, "image": image, "sha256": sha,
            "credit": asset.get("credit") or "来源未列署名", "rights": asset.get("rights") or "来源未列许可条款",
            "source_url": url(asset), "license_url": asset.get("license_url") or asset.get("rights_url") or "", "width": size[0], "height": size[1]}


def normalize(root, research, legacy_db=None):
    root = root.resolve()
    meta, source_rows, media, links = archive_inputs(root, research, legacy_db)
    header = {k: field(meta, k) for k in ("brand", "date", "scope")}
    records = indexed(source_rows)
    if not records:
        raise ValueError("archive has no model/source records")
    assets = indexed(media)
    styles = indexed(array(research, "styles"))
    limits = strings(research, "limits")
    dna = research.get("brand_dna")
    if not isinstance(dna, dict):
        raise ValueError("brand_dna: expected an object")
    field(dna, "conclusion")
    provisional = not styles and not dna.get("keywords") and bool(limits)
    if not provisional:
        check_keywords(dna)
    else:
        strings(dna, "keywords")
    known_ids(dna, "evidence_ids", records, empty=provisional)
    for style in styles.values():
        check_keywords(style)
        for k in ("name", "description", "colour_logic", "boundary"):
            field(style, k)
        known_ids(style, "evidence_ids", records)

    assignments = indexed(array(research, "assignments"), "record_id")
    if records.keys() != assignments.keys():
        missing = sorted(records.keys() - assignments.keys())[:4]
        extra = sorted(assignments.keys() - records.keys())[:4]
        raise ValueError(f"assignments must cover the archive exactly once; missing {missing}, extra {extra}")
    result_rows = []
    for rid, r in records.items():
        assignment = assignments[rid]
        field(r, "name")
        field(r, "kind")
        url(r)
        result_rows.append({**{k: r.get(k) or "" for k in
                               ("id", "name", "kind", "family", "generation", "period", "market", "chassis", "publisher", "source_url")},
                            "style_ids": known_ids(assignment, "style_ids", styles, empty=True),
                            "reason": field(assignment, "reason"), "raw": r})

    link_scopes = defaultdict(set)
    for rel in links:
        link_scopes[(rel["record_id"], rel["asset_id"])].add(rel["scope"])
    samples = []
    included_photos = set()
    sampled_styles = set()
    for sid, sample in indexed(array(research, "samples")).items():
        try:
            rid, aid, sty = (field(sample, k) for k in ("record_id", "asset_id", "style_id"))
            if rid not in records or aid not in assets or sty not in styles or sty not in assignments[rid]["style_ids"]:
                raise ValueError("unknown record, photo or style, or record not assigned to this style")
            result = measured(root, sample, assets[aid], records[rid], link_scopes)
            if result["sha256"] in included_photos:
                raise ValueError("duplicate photo content; choose one primary sample style for each view")
            included_photos.add(result["sha256"])
            sampled_styles.add(sty)
            samples.append(result)
        except (ValueError, OSError) as error:
            raise ValueError(f"sample {sid}: {error}") from error

    comparisons = array(research, "comparisons")
    for case in comparisons:
        if not isinstance(case, dict):
            raise ValueError("comparisons: expected objects")
        field(case, "title")
        field(case, "observation")
        known_ids(case, "evidence_ids", records)
    stats = []
    for s in array(research, "statistics"):
        if not isinstance(s, dict):
            raise ValueError("statistics: expected objects")
        if s.get("kind") not in ("availability", "allocation", "sales"):
            raise ValueError("statistic kind must be availability, allocation or sales")
        for k in ("label", "scope", "unit"):
            field(s, k)
        known_ids(s, "evidence_ids", records)
        n, d = s.get("numerator"), s.get("denominator")
        if type(n) != int or type(d) != int or not 0 <= n <= d or d == 0:
            raise ValueError("statistic: expected integer counts with 0 ≤ numerator ≤ denominator and denominator > 0")
        stats.append({**s, "pct": round(n * 100 / d, 1)})
    if (styles.keys() - sampled_styles or not stats) and not limits:
        raise ValueError("limits: explain missing photo samples or quantitative colour sources")
    return {**header, "brand_dna": dna, "styles": list(styles.values()), "comparisons": comparisons,
            "statistics": stats, "limits": limits, "records": result_rows, "samples": samples}
