#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Static checker for farmOS CSV import files (standard library only).

STATIC VALIDATION ONLY. It checks files against rules read from the farmOS
CSV importer source (rules/farmos-4x.json). Passing does NOT prove that a real
farmOS import will succeed; only importing into a farmOS instance can show that.

File naming convention (this tool's own, used to pick the importer rules and
the import order; files are processed in name order):
    NN_terms_<vocabulary>.csv     e.g. 01_terms_plant_type.csv
    NN_assets_<bundle>.csv        e.g. 04_assets_land.csv
    NN_logs_<bundle>[_label].csv  e.g. 12_logs_activity_irrigation.csv
"""
import argparse, csv, datetime, io, json, os, re, sys

ERROR, WARNING = "ERROR", "WARNING"
DEFAULT_RULES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules", "farmos-4x.json")
NAME_RE = re.compile(r"^\d+_(terms|assets|logs)_([a-z0-9]+(?:_[a-z0-9]+)*)(?:\.csv)$")
BOOLS = {"true", "false", "yes", "no", "1", "0", "on", "off"}
DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)?$")


class Report:
    def __init__(self):
        self.items = []

    def add(self, sev, file, row, msg):
        self.items.append((file, row or 0, sev, msg))

    def count(self, sev):
        return sum(1 for i in self.items if i[2] == sev)

    def render(self):
        lines = []
        for f, r, sev, msg in sorted(self.items, key=lambda i: (i[0], i[1], i[2])):
            lines.append(f"{f}:{r}: {sev}: {msg}" if r else f"{f}: {sev}: {msg}")
        return lines


def classify(name, bundles_by_kind):
    m = NAME_RE.match(name)
    if not m:
        return None
    kind = {"terms": "term", "assets": "asset", "logs": "log"}[m.group(1)]
    rest = m.group(2)
    if kind == "term":
        return kind, rest
    # Longest bundle name that prefixes the remainder (allows _label suffixes).
    for b in sorted(bundles_by_kind[kind], key=len, reverse=True):
        if rest == b or rest.startswith(b + "_"):
            return kind, b
    return kind, None


def read_csv(path, report, fname):
    """Encoding/format checks. Returns (header, rows) or None."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if not raw.strip():
        report.add(ERROR, fname, 0, "file is empty")
        return None
    if b"\x00" in raw:
        report.add(ERROR, fname, 0, "file contains NUL bytes (not a text CSV; UTF-16?)")
        return None
    if raw.startswith(b"\xef\xbb\xbf"):
        report.add(WARNING, fname, 1, "UTF-8 BOM present; it would become part of the first header name unless the importer strips it (not verified). Save as UTF-8 without BOM.")
        raw = raw[3:]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        line = raw[: e.start].count(b"\n") + 1
        report.add(ERROR, fname, line, f"not valid UTF-8 (byte offset {e.start})")
        return None
    if "\r\n" in text and re.search(r"(?<!\r)\n", text):
        report.add(WARNING, fname, 0, "mixed CRLF and LF line endings")
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows:
        report.add(ERROR, fname, 0, "no header row")
        return None
    return rows[0], rows[1:]


def parse_date(value):
    m = DATE_RE.match(value.strip())
    if not m:
        return None, "format"
    try:
        return datetime.date(int(m[1]), int(m[2]), int(m[3])), None
    except ValueError:
        return None, "calendar"


def check(directory, rules, today=None, allow_external=False):
    rep = Report()
    today = today or datetime.date.today()
    bundles = {"asset": rules["asset"]["bundles"], "log": rules["log"]["bundles"]}
    names = sorted(f for f in os.listdir(directory) if f.lower().endswith(".csv"))
    if not names:
        rep.add(ERROR, directory, 0, "no .csv files found")
        return rep

    assets = {}   # lower name -> (file index, row, bundle, display name)
    terms = {}    # (vocab, lower name) -> (file index, row)
    asset_dups = {}
    logs = []     # (file, row, bundle, date, row dict)
    multi = set(rules["multi_value_columns"])
    refs = rules["references"]
    pending_refs = []  # evaluated after all files are read, to tell "later" from "missing"

    for fi, fname in enumerate(names):
        cls = classify(fname, bundles)
        if cls is None:
            rep.add(ERROR, fname, 0, "name does not match NN_terms_<vocab>.csv / NN_assets_<bundle>.csv / NN_logs_<bundle>.csv")
            continue
        kind, bundle = cls
        if bundle is None:
            rep.add(ERROR, fname, 0, f"unknown {kind} bundle in file name (known: {', '.join(sorted(bundles[kind]))})")
            continue
        data = read_csv(os.path.join(directory, fname), rep, fname)
        if data is None:
            continue
        header, rows = data

        # Header checks.
        if len(set(header)) != len(header):
            rep.add(ERROR, fname, 1, "duplicate column headers")
        for h in header:
            if h != h.strip():
                rep.add(WARNING, fname, 1, f"header '{h}' has leading/trailing whitespace")
        if kind == "term":
            tb = rules["term"].get("bundles", {}).get(bundle, {})
            allowed = set(rules["term"]["columns"]) | set(tb.get("columns", [])); required = rules["term"]["required"]
            for col in tb.get("required_present", []):
                if col not in header:
                    rep.add(ERROR, fname, 1, f"column '{col}' must be present (blank cells are fine); a CSV without it makes the {bundle} importer throw an exception")
        else:
            spec = rules[kind]
            allowed = set(spec["columns"]) | set(spec["bundles"][bundle].get("columns", []))
            required = list(spec["required"]) + spec["bundles"][bundle].get("required", [])
        for h in header:
            if h.strip() not in allowed:
                rep.add(WARNING, fname, 1, f"column '{h}' is not an importer column for {kind} '{bundle}' (data would be ignored or fail; not verified)")
        for col in required:
            if col not in header:
                rep.add(ERROR, fname, 1, f"required column '{col}' is missing")

        for ri, raw_row in enumerate(rows, start=2):
            if not any(c.strip() for c in raw_row):
                rep.add(WARNING, fname, ri, "blank row")
                continue
            if len(raw_row) != len(header):
                rep.add(ERROR, fname, ri, f"has {len(raw_row)} cells but header has {len(header)}")
                continue
            row = dict(zip(header, raw_row))
            for col in required:
                if col in row and not row[col].strip():
                    rep.add(ERROR, fname, ri, f"required value '{col}' is empty")

            # Identifiers / duplicates / separators.
            if kind in ("term", "asset") and row.get("name", "").strip():
                nm = row["name"].strip()
                if "," in nm:
                    rep.add(ERROR, fname, ri, f"name '{nm}' contains a comma; lookup columns are split on commas so it could never be referenced")
                key = (bundle, nm.lower()) if kind == "term" else nm.lower()
                if kind == "asset":
                    if key in assets:
                        pf, pr = assets[key][0], assets[key][1]
                        rep.add(WARNING, fname, ri, f"asset name '{nm}' duplicates {names[pf]}:{pr}; lookups are case-insensitive so references are ambiguous")
                    else:
                        assets[key] = (fi, ri, bundle, nm)
                else:
                    if key in terms:
                        rep.add(WARNING, fname, ri, f"term '{nm}' duplicates {names[terms[key][0]]}:{terms[key][1]} in vocabulary '{bundle}'")
                    else:
                        terms[key] = (fi, ri)

            # Value checks.
            for col in rules["boolean_columns"]:
                v = row.get(col, "").strip().lower()
                if v and v not in BOOLS:
                    rep.add(WARNING, fname, ri, f"'{col}' value '{row[col]}' is not a common boolean (accepted values not fully verified)")
            for col, spec in rules["enums"].items():
                v = row.get(col, "").strip()
                if v and v not in spec["values"]:
                    rep.add(WARNING, fname, ri, f"'{col}' value '{v}' not in {spec['values']} (source: {spec['source']})")
            if row.get("quantity", "").strip():
                try:
                    float(row["quantity"])
                except ValueError:
                    rep.add(ERROR, fname, ri, f"quantity '{row['quantity']}' is not numeric")
                if not row.get("quantity units", "").strip():
                    rep.add(WARNING, fname, ri, "quantity has no units")
            d = None
            for col in rules["date_columns"]:
                v = row.get(col, "").strip()
                if not v:
                    continue
                dv, why = parse_date(v)
                if why == "format":
                    rep.add(WARNING, fname, ri, f"'{col}' value '{v}' is not ISO (YYYY-MM-DD[ HH:MM]); the importer uses PHP strtotime() so it may parse, but this tool cannot verify it")
                elif why == "calendar":
                    rep.add(ERROR, fname, ri, f"'{col}' value '{v}' is not a real calendar date")
                elif col == "timestamp":
                    d = dv
                    if dv > today:
                        rep.add(WARNING, fname, ri, f"timestamp {v} is after {today}")
            if kind == "log":
                logs.append((fname, ri, bundle, d, row))

            # Queue reference checks (definitions in this row are registered above).
            for ref in refs:
                if ref["kind"] != kind or ref.get("bundle", bundle) != bundle:
                    continue
                v = row.get(ref["column"], "")
                items = [x.strip() for x in v.split(",")] if ref["column"] in multi else [v.strip()]
                for it in [i for i in items if i]:
                    pending_refs.append((fi, fname, ri, ref, it))
            if kind == "term" and row.get("parent", "").strip():
                pending_refs.append((fi, fname, ri, {"column": "parent", "target": f"term:{bundle}"}, row["parent"].strip()))

    # Resolve references now that every definition is known.
    for fi, fname, ri, ref, name in pending_refs:
        target = ref["target"]
        if target == "asset":
            found = assets.get(name.lower())
            if found and ref.get("target_bundles") and found[2] not in ref["target_bundles"]:
                rep.add(ERROR, fname, ri, f"'{ref['column']}' references '{name}', a {found[2]} asset; expected {ref['target_bundles']}")
                continue
            what = "asset"
        else:
            vocab = target.split(":", 1)[1]
            found = terms.get((vocab, name.lower()))
            what = f"term in '{vocab}'"
        if not found:
            sev = WARNING if allow_external else ERROR
            rep.add(sev, fname, ri, f"'{ref['column']}' references {what} '{name}' that is not defined in this dataset (the importer skips the row if it does not exist on the server)")
        elif (found[0], found[1]) >= (fi, ri):
            rep.add(ERROR, fname, ri, f"'{ref['column']}' references {what} '{name}' defined later at {names[found[0]]}:{found[1]}; import order would skip this row")

    # Heuristic chronology (not importer rules).
    planting = set(rules["heuristics"]["planting_log_bundles"])
    first = {}
    for fname, ri, b, d, row in logs:
        if b in planting and d:
            for a in [x.strip().lower() for x in row.get("assets", "").split(",") if x.strip()]:
                first[a] = min(d, first.get(a, d))
    for fname, ri, b, d, row in logs:
        if b in planting or not d:
            continue
        for a in [x.strip().lower() for x in row.get("assets", "").split(",") if x.strip()]:
            if a in first and d < first[a]:
                rep.add(WARNING, fname, ri, f"[heuristic] log dated {d} precedes the first planting log of '{assets[a][3]}' ({first[a]})")
    for key, (fi, ri, b, nm) in assets.items():
        if b == "plant" and key not in first:
            rep.add(WARNING, names[fi], ri, f"[heuristic] plant '{nm}' has no seeding/transplanting log")
    return rep


def main(argv=None):
    p = argparse.ArgumentParser(description="Static checker for farmOS CSV import files. Not an import test.")
    p.add_argument("directory")
    p.add_argument("--rules", default=DEFAULT_RULES)
    p.add_argument("--today", type=datetime.date.fromisoformat, help="date used for future-date warnings (default: today)")
    p.add_argument("--allow-external-refs", action="store_true", help="treat references not defined in the dataset as warnings (they may already exist on the server)")
    p.add_argument("--strict", action="store_true", help="exit non-zero on warnings too")
    a = p.parse_args(argv)
    with open(a.rules, encoding="utf-8") as fh:
        rules = json.load(fh)
    rep = check(a.directory, rules, a.today, a.allow_external_refs)
    for line in rep.render():
        print(line)
    e, w = rep.count(ERROR), rep.count(WARNING)
    print(f"\n{e} error(s), {w} warning(s). STATIC CHECK ONLY: this does not prove the files will import into farmOS.")
    return 1 if e or (a.strict and w) else 0


if __name__ == "__main__":
    sys.exit(main())
