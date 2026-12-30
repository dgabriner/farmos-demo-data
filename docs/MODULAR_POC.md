# Modular scenario proof of concept: orchard (experimental)

Branch `experiment/modular-orchard-scenario`. **Experimental and for discussion.** It shows that
one operation type can be selected from the existing dataset and imported on its own. It does not
propose a manifest format, and nothing here touches farm_demo. The full California dataset in
`data/` is unchanged (a test asserts that selecting everything reproduces it byte for byte).

## What was built

- `scripts/select_scenario.py` writes a subset of the dataset (same file names, headers and row
  order, so the existing importers and checker work unchanged) plus an `expected.json`.
- A scenario is only a list of **seed asset names** (a dict in the script, deliberately not a
  file format) and the scenarios it depends on. Everything else is derived:
  logs whose assets are all seeds come along, then every referenced record (parent land,
  equipment, plant types, seasons, equipment types) is pulled in by following the reference
  columns already described in `rules/farmos-4x.json`. A reference that resolves to nothing is an
  error, never a silent skip.
- `--minimal` skips the declared dependency scenario (`farm-base`) and takes only what is referenced.
- The selector also derives the farmOS modules a selection needs, and CI enables only those.
- `scripts/import_csvs.php` (when `expected.json` is present) compares the database with the
  selection: exact term, asset and log name sets (nothing missing, nothing extra, no duplicates),
  each asset's bundle, parents, plant type, season and equipment type, and each log's bundle,
  assets, locations and equipment.
- CI job `scenario` imports each selection into its own fresh farmOS container.

```
python scripts/select_scenario.py --scenario orchard --out build/orchard
python scripts/select_scenario.py --scenario orchard --scenario vineyard --out build/both
python scripts/select_scenario.py --scenario orchard --minimal --out build/orchard-min
```

## Expected and actual counts

Expected comes from the selector (from the CSV rows); actual is counted in the farmOS database
after import (CI run 52840969442, farmOS 4.x image digest `sha256:a441...a7a1`, SQLite).

| Selection | Terms | Assets | Logs | Modules | Import result | Relationship comparisons |
|---|---|---|---|---|---|---|
| `orchard` (with `farm-base`) | 5 / 5 | 8 / 8 | 9 / 9 | 17 | pass, 0 skipped, 0 messages | 64, 0 mismatches |
| `orchard --minimal` | 3 / 3 | 4 / 4 | 5 / 5 | 13 | pass, 0 skipped, 0 messages | 38, 0 mismatches |
| `vineyard` | 5 / 5 | 8 / 8 | 8 / 8 | 17 | pass, 0 skipped, 0 messages | 60, 0 mismatches |
| `field-crops` | 6 / 6 | 10 / 10 | 12 / 12 | 18 | pass, 0 skipped, 0 messages | 82, 0 mismatches |
| `orchard` + `vineyard` | 6 / 6 | 10 / 10 | 13 / 13 | 17 | pass, 0 skipped, 0 messages | 86, 0 mismatches |
| `all` (full dataset, via the selector) | 8 / 8 | 14 / 14 | 21 / 21 | 18 | pass, 0 skipped, 0 messages | 130, 0 mismatches |
| Full dataset (original job, unchanged) | 8 / 8 | 14 / 14 | 21 / 21 | 18 | pass | count checks only |

Format is expected / actual. Each CSV file's rows equalled its imported count with 0 migration
messages in every case. Plants resolved to their fields (Almond Block 1 to North Orchard Block;
Cabernet Block A to Vineyard Block A). The combined selection equals the union of the two
single selections (checked in a unit test; the full-dataset row is the union of all three crops plus base); the 14 shared records (4 terms, 6 assets and 4 logs, all from
`farm-base`) appear once: 22 + 21 records selected separately, 29 combined.

Each row is a separate job with its own fresh container. Job times: under about a minute each. Static job: 34 unit tests (24 existing + 10 new), and the
`--strict` checker on six selections. CI also runs `diff -r` between the `all` selection and the
original dataset: identical.

## Verification that the verifier can fail

A throwaway branch (deleted afterwards; run 52839586422, on the orchard job) tampered with `expected.json` (wrong
parent, a missing log, an extra asset). The import job failed with exactly those 3 mismatches.
Without that, "0 mismatches" would say little.

## Dependency findings

1. **Declared and referenced dependencies differ.** `MODULAR_DESIGN.md` says orchard depends on
   `core` and `equipment-irrigation`. By reference, orchard needs only the property, the pump and
   the season and equipment-type terms. The tractor, sprayer, shed, reservoir and the four logs
   that belong to them (3 maintenance, 1 reservoir observation) are in no orchard record's
   references: 4 of the 8 default orchard assets and 4 of its 9 logs are "ambient farm
   infrastructure", not dependencies. The minimal orchard is 4 assets and 5 logs.
2. **The sprayer is shared only in a narrative sense.** Its notes say "orchard and vineyard", but
   the only record that references it is a vineyard log. In the combined selection it is a
   single record belonging to `farm-base`.
3. **Names as keys worked.** No collisions, and every reference resolves by name. Logs are not
   referenced by anything, so their names only had to be unique for the verifier.
4. **Shared records appear once** because a record is selected or not; it is never copied.
5. **Modules can be derived.** Minimal orchard imports without the structure, water, maintenance and
   seeding modules (13 of the dataset's 18). No hidden module dependency appeared.
6. **File-number gaps are harmless.** A selection omits empty files, so numbering has gaps
   (no `10_logs_seeding.csv` for orchard); both the checker and importer script sort by name.
7. **Log ownership is a rule, not a fact.** A log is in a selection if all its assets are seeds.
   A pump selected only by reference does not bring its maintenance log. That is a modelling
   decision (see questions).

## Lessons learned

- Seeds plus reference closure is much less to maintain than listing every record per scenario,
  and it turned the design doc's hand-made dependency table into something checkable.
- The most useful check is comparing the database with an independently computed expectation;
  row counts alone cannot see a mis-linked parent or a skipped lookup.
- Passing first time was not trusted until the negative control showed a mismatch is caught.
- Re-expressing the dataset as a subset also tested the dataset's own hygiene: nothing needed
  fixing.

## Status

The branch is based on `main` at `a952344`. A separate CSV-checker usability branch
(`feature/csv-check-usability`) is being finalized independently and touches `README.md` and
`docs/IMPORT_TESTING.md` too; this branch will be synchronized and re-tested after it merges.
The dataset files are identical to `main`.

## Limits of this experiment

- One database (SQLite), one image digest, farmOS 4.x, not through the farm_demo module.
- Selected from the CSVs, not generated; no geometry, no relative dates.
- Not tested: adding a scenario to a site that already has another (re-import / duplicates).
- `expected.json` is derived from the same CSV rows, so it catches import problems but not
  errors in the dataset itself.

## Open design questions

1. Is the default for a crop scenario "plus ambient infrastructure" (as now) or "only what it
   references"? Both work; which demo is better to show new users?
2. Should logs follow an asset pulled in by reference (the pump's maintenance log)?
3. Should shared infrastructure be one scenario (`farm-base`), or two (core land, equipment)?
4. Adding a scenario to an existing demo site: stable names make skip-if-exists possible, but
   whether the CSV migrations update or duplicate on re-run is untested.
5. CSV directories per scenario (this repository's route) or PHP/YAML content in farm_demo?
6. Relative vs absolute dates, and scenario-specific geometry.
7. Where the seed list should live (code, a small file beside each scenario, or implied by a
   directory) is open on purpose; this branch fixes nothing.

## Recommendation for farm_demo

Do not adopt a manifest yet. If the maintainers like the direction:

1. Keep the unit of selection small: an operation type is a short list of root assets (here, two
   names), with dependencies computed from reference columns rather than hand-listed.
2. Have the demo module build an import plan (selected records, derived modules) before
   importing, and fail on any unresolved reference.
3. Gate every combination offered to users in CI the way this branch does: fresh install, only
   the derived modules, compare the database with the plan.
4. Decide questions 1 and 4 first; they change the user experience the most.
