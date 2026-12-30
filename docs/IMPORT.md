# Importing the dataset

Target: farmOS 4.x, stock `farm_import_csv` importers. No custom code is needed.

## Modules to enable

`farm_import_csv`, `farm_land`, `farm_land_types`, `farm_structure`, `farm_structure_types`,
`farm_water`, `farm_equipment`, `farm_equipment_type`, `farm_plant`, `farm_plant_type`,
`farm_season`, `farm_transplanting`, `farm_seeding`, `farm_input`, `farm_activity`,
`farm_maintenance`, `farm_observation`, `farm_harvest`.

## Order (dependency order = file order)

Import the files in name order. Each file is imported with the importer in the second column.
Terms referenced by assets, and assets referenced by logs, must already exist: **lookups skip a
row silently when the referenced term or asset is missing**, so check row counts after each file.

| File | Importer | Depends on |
|---|---|---|
| `01_terms_plant_type.csv` | Taxonomy term: plant type | none |
| `02_terms_season.csv` | Taxonomy term: season | none |
| `03_terms_equipment_type.csv` | Taxonomy term: equipment type | none |
| `04_assets_land.csv` | Asset: land | none (fields reference `Demo Farm Property` as parent, defined in the same file, earlier row) |
| `05_assets_structure.csv`, `06_assets_water.csv` | Asset: structure, water | `04` (parent) |
| `07_assets_equipment.csv` | Asset: equipment | `03` |
| `08_assets_plant.csv` | Asset: plant | `01`, `02` |
| `09`-`15` logs | Log: transplanting, seeding, input, activity, maintenance, observation, harvest | `04`-`08` |

Notes:

- `01_terms_plant_type.csv` must keep its `crop family` column (blank is fine). Without it the
  plant_type importer throws a `trim()` TypeError on farmOS 4.x; this was found by the import test.
- Asset names must be unique and contain no commas (lookup columns split on commas).
- Dates are absolute (2021-2026). No geometry is included.

## Via the farmOS UI

For each file, in order: open the farmOS CSV import page, choose the importer from the table above,
upload the file and import. The exact menu location depends on the farmOS version and was not
verified here; the UI path has not been tested, only the drush path below.

## Via drush (what CI does)

`scripts/import_csvs.php` runs every file with the matching migration and fails on any skipped
row, wrong entity count, or log without an asset:

```
drush php:script scripts/import_csvs.php
```

It expects the CSVs under `public://demo/`. See `.github/workflows/ci.yml` for the full,
working sequence (`site-install`, `drush en`, copy files, run script).

## Static check first

```
python farmos_csv_check.py data/california-diversified-farm
```
