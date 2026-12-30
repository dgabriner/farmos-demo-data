# Proposal: modular scenarios (for discussion, not implemented)

Context: the farm_demo maintainer suggested letting users pick the type of operation when
generating demo records. This note explores how the existing dataset could be split into
reusable scenarios. **The design below is not implemented; the working dataset in `data/` is unchanged,
and nothing should change in farm_demo before discussing the design with the maintainers.**
A small experiment on the branch `experiment/modular-orchard-scenario` selects and imports the
orchard (and orchard + vineyard) from the unchanged dataset without a manifest: see
[MODULAR_POC.md](MODULAR_POC.md). It found that orchard's referenced dependencies are smaller
than the `equipment-irrigation` scenario proposed here.

## What the current data contains

Counts by candidate scenario (8 terms, 14 assets, 21 logs in total):

| Scenario | Terms | Assets | Logs | Depends on |
|---|---|---|---|---|
| `core` | season 2026 | property, equipment shed, reservoir | none | none |
| `equipment-irrigation` | 3 equipment types | tractor, sprayer, pump | 3 maintenance, 1 reservoir observation | core |
| `orchard` | almond | North Orchard Block, Almond Block 1 | 5 | core, equipment-irrigation |
| `vineyard` | wine grape | Vineyard Block A, Cabernet Block A | 4 | core, equipment-irrigation |
| `field-crops` | potato, wheat | Potato Field 1, Wheat Field 1, 2 plant assets | 8 | core, equipment-irrigation |

## Cross-references that shape the split

- Every field's `parents` is `Demo Farm Property`, so all crop scenarios need `core`.
- Season `2026` is used by all four plant assets: shared, so it lives in `core` once.
- Irrigation logs in all three crop scenarios reference `Irrigation Pump 1`, and the vineyard
  spray log references `Air-Blast Sprayer`. Crop scenarios therefore depend on the equipment
  scenario. The sprayer is shared by orchard and vineyard (so it cannot belong to either).
- Tractor and sprayer maintenance logs are not tied to any crop; they belong with the equipment.
- Plant types and the other crop terms are used by one scenario each.

## Design rules

1. **Each record is defined in exactly one scenario.** Shared records live in a shared
   scenario that others declare as a dependency, never copied. This is what lets scenarios
   combine without duplicates.
2. **Names are the keys.** The importers look terms and assets up by name, so names must be
   globally unique across all scenarios, comma-free, and stable. Unique-name collisions
   between scenarios are checkable in CI.
3. **A scenario may reference only its own records and those of declared dependencies.**
   The static checker already detects missing and out-of-order references; it would be run on
   each scenario together with its dependency closure.
4. **Import order = topological order of dependencies**, then file order within a scenario
   (terms, assets, logs, as now). With the dependency declared, scenario-by-scenario
   import is enough; no global "all terms first" phase is needed.
5. **Dates:** the data uses absolute dates (2021-2026). Making them relative to the install
   date would keep demos looking current; that would need either a templating step or
   importer support and is a question for the maintainers.

## Proposed layout

```
scenarios/
  core/
    scenario.yml
    01_terms_season.csv
    02_assets_land.csv            # Demo Farm Property
    03_assets_structure.csv
    04_assets_water.csv
  equipment-irrigation/
    scenario.yml                  # depends: [core]
    01_terms_equipment_type.csv
    02_assets_equipment.csv
    03_logs_maintenance.csv
    04_logs_observation.csv       # reservoir level
  orchard/
    scenario.yml                  # depends: [core, equipment-irrigation]
    01_terms_plant_type.csv
    02_assets_land.csv
    03_assets_plant.csv
    04_logs_*.csv
  vineyard/                       # same shape
  field-crops/                    # same shape
```

`scenario.yml` (illustrative):

```yaml
id: orchard
label: Almond orchard
description: Mature almond block with fertigation, irrigation and harvest.
depends: [core, equipment-irrigation]
modules: [farm_land, farm_plant, farm_transplanting, farm_input, farm_activity, farm_observation, farm_harvest]
```

The `modules` list lets the demo module enable only what a chosen scenario needs.

## Integration with a future farm_demo

farm_demo would read the selected scenario ids (a form or drush option), resolve the
dependency closure, sort topologically, and run the same `csv_*` migrations in that order,
as `scripts/import_csvs.php` does now. Whether files stay as CSVs or become migration/YAML
content is the maintainers' call. This repository's CI could test every single scenario and
a combined "all" install, so every combination offered to users is known to import.

## Alternatives considered

- **Keep equipment inside `core`** (simplest; only property + equipment + crops). Fewer
  dependencies, but a user who wants only "vineyard" gets a tractor and pump they may not want.
- **Make equipment references optional** (no equipment in crop logs, equipment-irrigation as a
  pure add-on). Needs variant log files or a templating step. More flexible, more machinery.
- **One monolithic file set per operation type**: easiest to read, but shared records are
  duplicated and combining two would collide on names.

Recommendation: the dependency layout above, because the current data already has real shared
records and the cost is a small manifest.

## Open questions (for the maintainers)

- Is a per-scenario CSV directory acceptable, or should demo content be generated in PHP?
- Should scenarios include geometry (not in this dataset today)?
- Relative or absolute dates?
- Does re-running an import duplicate records? (Not yet tested; it affects whether "add a
  scenario to an existing demo site" is supported.)
- Preferred naming and numbering conventions, and scope of operation types.
