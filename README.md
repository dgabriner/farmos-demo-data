# farmos-demo-data

Synthetic demo records for [farmOS](https://farmos.org), as CSV files for the stock
`farm_import_csv` importers, plus a small static checker and an automated import test.

**This is an independent community repository. It is not an official farmOS or
farm_demo repository and is not endorsed by the farmOS project.** It was started in
response to the [farm_demo community discussion](https://farmos.discourse.group/t/farmos-demo-records-module/2606),
as material the maintainers and community can look at, reuse, or reshape for the
[farm_demo](https://www.drupal.org/project/farm_demo) module. Nothing here changes farm_demo.

## What is in it

| Path | Contents |
|---|---|
| `data/california-diversified-farm/` | The dataset: almonds, wine grapes, potatoes and wheat, with irrigation and equipment maintenance. 15 CSV files, 8 terms, 14 assets, 21 logs, no geometry. |
| `farmos_csv_check.py`, `rules/` | Static checker (Python standard library only). Rules are read from the farmOS 4.x CSV importer source and each cites its source path. |
| `tests/` | 42 unit tests: the checker (32, plus deliberately invalid CSV fixtures) and the experimental scenario selector (10). |
| `scripts/select_scenario.py` | **Experimental (branch only):** selects scenarios (orchard, vineyard, field crops, or combinations) from the dataset; see [docs/MODULAR_POC.md](docs/MODULAR_POC.md). |
| `scripts/import_csvs.php` | Runs the farmOS CSV migrations in file order inside a farmOS container and counts what was actually imported. |
| `.github/workflows/ci.yml` | Static checks, then a real import into a throwaway farmOS container. |
| `docs/` | [Check your own CSVs](docs/CHECK_YOUR_CSVS.md), [import instructions](docs/IMPORT.md), [import testing](docs/IMPORT_TESTING.md), [modular scenario proposal](docs/MODULAR_DESIGN.md), [realism review](docs/DATASET_REVIEW.md). |

All records are synthetic: invented names, quantities and dates, no real location,
person, supplier or farm. The values illustrate import structure and are **not agronomic
benchmarks**; some yields and rates are unrealistic (see the [realism review](docs/DATASET_REVIEW.md)).

## Validation status

- **Static validation: passes.** `farmos_csv_check.py` reports 0 errors and 0 warnings on the dataset; the 42 unit tests pass.
- **Import test: passes once, on farmOS 4.x with SQLite, in CI.** All 15 files imported with 0 skipped rows; 14 assets and 21 logs were created, every log has an asset, and each plant resolves to its field. Details and limits in [docs/IMPORT_TESTING.md](docs/IMPORT_TESTING.md).
- **Not yet done:** import via the farm_demo module itself, a MySQL/PostgreSQL database, a tagged farmOS release, re-import (duplicate) behavior, and review by farmOS maintainers.

Targets farmOS 4.x (rules read from farmOS commit `c5c2b59`; tested image `farmos/farmos:4.x`).

## Quick start

```
python farmos_csv_check.py data/california-diversified-farm
python -m unittest discover -s tests
```

To import into farmOS, see [docs/IMPORT.md](docs/IMPORT.md). The files must be imported in
file-name order.

## Licensing and attribution

GPL-2.0-or-later (see `LICENSE`), the same license as farmOS and farm_demo, so the material
can be reused there. The dataset itself is original. The import script mirrors the approach
of farmOS's `CsvImportTestBase::importCsv()`, and the checker's rules are derived from the
farmOS CSV importer source (both GPL-2.0-or-later, by the farmOS contributors); the checker and script
are otherwise original. No farm_demo or farmOS data or templates are copied.

## Contributing

Issues and suggestions are welcome, especially from people who know the farm types
better than the author, and from farm_demo maintainers on layout and scope.
