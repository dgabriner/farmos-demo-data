#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""EXPERIMENTAL scenario selector (proof of concept, not a proposed format).

Writes a subset of data/california-diversified-farm/ to an output directory, with
the same file names, headers and row order, so the existing importers and static
checker work on it unchanged. The source dataset is never modified.

How a selection is made (see docs/MODULAR_POC.md):
  1. Each scenario is only a list of seed *asset names* (SCENARIOS below) plus
     the scenarios it depends on (DEPENDS). Nothing else is declared.
  2. Logs whose assets are all seed assets come along ("scenario logs").
  3. Everything those records reference (parent land, equipment, plant types,
     seasons, equipment types, ...) is pulled in by following the reference
     columns in rules/farmos-4x.json. Dependencies are derived, not listed.
  4. A reference that resolves to nothing is an error, never a silent skip.

Also writes expected.json (what a correct import must contain), which
scripts/import_csvs.php compares with the real database when it is present.
"""
import argparse, csv, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import farmos_csv_check as chk  # noqa: E402

DEFAULT_SRC = os.path.join(ROOT, "data", "california-diversified-farm")

# Seed assets per scenario. Experimental: lives in code on purpose, not in a manifest.
SCENARIOS = {
    "farm-base": ["Demo Farm Property", "Equipment Shed", "Irrigation Reservoir",
                  "Orchard Tractor", "Air-Blast Sprayer", "Irrigation Pump 1"],
    "orchard": ["North Orchard Block", "Almond Block 1"],
    "vineyard": ["Vineyard Block A", "Cabernet Block A"],
    "field-crops": ["Potato Field 1", "Wheat Field 1", "Russet Potatoes 2026", "Wheat 2025-26"],
}
DEPENDS = {"orchard": ["farm-base"], "vineyard": ["farm-base"], "field-crops": ["farm-base"]}

# Importer file kinds -> farmOS modules that provide them (for enabling only what is needed).
TERM_MODULES = {"plant_type": ["farm_plant_type"], "season": ["farm_season"],
                "equipment_type": ["farm_equipment_type"]}
ASSET_MODULES = {"land": ["farm_land", "farm_land_types"], "structure": ["farm_structure", "farm_structure_types"],
                 "water": ["farm_water"], "equipment": ["farm_equipment"], "plant": ["farm_plant"]}


class SelectError(Exception):
    pass


def lower(s):
    return s.strip().lower()


def load(src, rules):
    """Returns (files, records). files: name -> (kind, bundle, header, [rows]); records: key -> record."""
    bundles = {"asset": rules["asset"]["bundles"], "log": rules["log"]["bundles"]}
    files, records = {}, {}
    for fname in sorted(f for f in os.listdir(src) if f.lower().endswith(".csv")):
        cls = chk.classify(fname, bundles)
        if cls is None or cls[1] is None:
            raise SelectError(f"{fname}: not a recognised importer file name")
        kind, bundle = cls
        with open(os.path.join(src, fname), newline="", encoding="utf-8") as fh:
            reader = list(csv.reader(fh))
        header, rows = reader[0], [r for r in reader[1:] if any(c.strip() for c in r)]
        recs = []
        for i, cells in enumerate(rows, start=2):
            row = dict(zip(header, cells))
            name = row["name"].strip()
            key = (("term", bundle, lower(name)) if kind == "term"
                   else ("asset", lower(name)) if kind == "asset" else ("log", lower(name)))
            if key in records:
                raise SelectError(f"{fname}:{i}: duplicate {kind} '{name}' in source (names are the keys)")
            rec = {"key": key, "kind": kind, "bundle": bundle, "file": fname, "row": i,
                   "cells": cells, "d": row, "name": name}
            records[key] = rec
            recs.append(rec)
        files[fname] = (kind, bundle, header, recs)
    return files, records


def refs_of(rec, rules):
    """Yield (column, target key, name as written) for every reference this record makes."""
    multi = set(rules["multi_value_columns"])
    for ref in rules["references"]:
        if ref["kind"] != rec["kind"] or ref.get("bundle", rec["bundle"]) != rec["bundle"]:
            continue
        v = rec["d"].get(ref["column"], "")
        items = [x.strip() for x in v.split(",")] if ref["column"] in multi else [v.strip()]
        for it in filter(None, items):
            yield ref["column"], (("asset", lower(it)) if ref["target"] == "asset"
                                  else ("term", ref["target"].split(":", 1)[1], lower(it))), it
    if rec["kind"] == "term" and rec["d"].get("parent", "").strip():
        yield "parent", ("term", rec["bundle"], lower(rec["d"]["parent"])), rec["d"]["parent"].strip()


def expand(names, minimal):
    order = []

    def visit(n):
        if n not in SCENARIOS:
            raise SelectError(f"unknown scenario '{n}' (known: {', '.join(sorted(SCENARIOS))}, all)")
        if not minimal:
            for d in DEPENDS.get(n, []):
                visit(d)
        if n not in order:
            order.append(n)
    for n in (list(SCENARIOS) if "all" in names else names):
        visit(n)
    return order


def select(src, names, minimal=False, rules=None):
    """Returns dict(scenarios, selected{key: reason}, files, records)."""
    if rules is None:
        with open(chk.DEFAULT_RULES, encoding="utf-8") as fh:
            rules = json.load(fh)
    files, records = load(src, rules)
    scenarios = expand(names, minimal)
    seeds = set()
    for s in scenarios:
        for a in SCENARIOS[s]:
            k = ("asset", lower(a))
            if k not in records:
                raise SelectError(f"scenario '{s}' seed asset '{a}' does not exist in {src}")
            seeds.add(k)
    selected = {k: "seed asset" for k in seeds}
    for rec in records.values():
        if rec["kind"] == "log":
            asset_keys = {("asset", lower(a)) for a in rec["d"].get("assets", "").split(",") if a.strip()}
            if asset_keys and asset_keys <= seeds:
                selected[rec["key"]] = "scenario log"
    errors = []
    queue = list(selected)
    while queue:
        rec = records[queue.pop()]
        for col, target, shown in refs_of(rec, rules):
            if target not in records:
                errors.append(f"{rec['file']}:{rec['row']} '{rec['name']}': '{col}' references missing '{shown}'")
            elif target not in selected:
                selected[target] = f"referenced by {rec['name']} ({col})"
                queue.append(target)
    if errors:
        raise SelectError("broken references in selection:\n  " + "\n  ".join(errors))
    return {"scenarios": scenarios, "selected": selected, "files": files, "records": records}


def modules_for(sel):
    mods = {"farm_import_csv"}
    for kind, bundle, header, recs in sel["files"].values():
        if not any(r["key"] in sel["selected"] for r in recs):
            continue
        if kind == "term":
            mods.update(TERM_MODULES[bundle])
        elif kind == "asset":
            mods.update(ASSET_MODULES[bundle])
        else:
            mods.add(f"farm_{bundle}")
    # Logs that use the equipment field need the equipment module even if no equipment
    # *asset* file were selected; the reference closure guarantees one is, so nothing extra.
    return sorted(mods)


def expected_of(sel):
    """What a correct import must contain, derived from the selected rows only."""
    selected, out = sel["selected"], {"scenarios": sel["scenarios"], "terms": {}, "assets": {}, "logs": {}}
    split = lambda rec, col: sorted(x.strip() for x in rec["d"].get(col, "").split(",") if x.strip())
    for key in selected:
        rec = sel["records"][key]
        if rec["kind"] == "term":
            out["terms"].setdefault(rec["bundle"], []).append(rec["name"])
        elif rec["kind"] == "asset":
            out["assets"][rec["name"]] = {
                "bundle": rec["bundle"], "parents": split(rec, "parents"),
                "plant_type": rec["d"].get("plant type", "").strip(), "season": rec["d"].get("season", "").strip(),
                "equipment_type": rec["d"].get("equipment type", "").strip()}
        else:
            out["logs"][rec["name"]] = {"bundle": rec["bundle"], "assets": split(rec, "assets"),
                                         "locations": split(rec, "locations"), "equipment": split(rec, "equipment")}
    for v in out["terms"].values():
        v.sort()
    out["modules"] = modules_for(sel)
    return out


def write(sel, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for old in os.listdir(out_dir):
        if old.endswith(".csv") or old == "expected.json":
            os.remove(os.path.join(out_dir, old))
    for fname, (kind, bundle, header, recs) in sel["files"].items():
        rows = [r["cells"] for r in recs if r["key"] in sel["selected"]]
        if not rows:
            continue
        with open(os.path.join(out_dir, fname), "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(header)
            w.writerows(rows)
    exp = expected_of(sel)
    with open(os.path.join(out_dir, "expected.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(exp, fh, indent=1, sort_keys=True)
        fh.write("\n")
    return exp


def summary(sel, exp):
    n_terms = sum(len(v) for v in exp["terms"].values())
    lines = [f"scenarios (import order of dependencies): {', '.join(sel['scenarios'])}",
             f"selected: {n_terms} terms, {len(exp['assets'])} assets, {len(exp['logs'])} logs "
             f"(of {sum(1 for k in sel['records'] if k[0] == 'term')} / "
             f"{sum(1 for k in sel['records'] if k[0] == 'asset')} / "
             f"{sum(1 for k in sel['records'] if k[0] == 'log')} in the source)"]
    pulled = [(sel["records"][k]["kind"], sel["records"][k]["name"], r) for k, r in sel["selected"].items()
              if r.startswith("referenced")]
    lines.append(f"pulled in by reference only ({len(pulled)}):")
    lines += [f"  {kind} '{name}' <- {why}" for kind, name, why in sorted(pulled)]
    lines.append("modules: " + " ".join(exp["modules"]))
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description="EXPERIMENTAL: write a scenario subset of the demo dataset.")
    p.add_argument("--scenario", action="append", help=f"repeatable; one of {', '.join(sorted(SCENARIOS))}, all")
    p.add_argument("--minimal", action="store_true",
                   help="do not add the declared dependency scenario (farm-base); take only what is referenced")
    p.add_argument("--src", default=DEFAULT_SRC)
    p.add_argument("--out", required=True)
    p.add_argument("--print-modules", action="store_true", help="print only the module list of an existing --out and exit")
    a = p.parse_args(argv)
    if a.print_modules:
        with open(os.path.join(a.out, "expected.json"), encoding="utf-8") as fh:
            print(" ".join(json.load(fh)["modules"]))
        return 0
    if not a.scenario:
        p.error("--scenario is required")
    try:
        sel = select(a.src, a.scenario, a.minimal)
    except SelectError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(summary(sel, write(sel, a.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
