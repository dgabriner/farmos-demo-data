# Diversified California farm (synthetic)

Synthetic data for a diversified California operation: almonds, wine grapes,
potatoes and wheat, with irrigation and equipment maintenance. All names,
quantities and dates are invented. No geometry is included.

Import with the farmOS CSV importers (`farm_import_csv`), **in file order**.
Lookups for taxonomy terms (plant type, season, equipment type) skip rows whose
term does not exist, and asset/location/equipment references must already exist.

| File | Importer |
|---|---|
| 01-03 | Taxonomy term: Crop/variety, Season, Equipment type |
| 04-08 | Asset: Land, Structure, Water, Equipment, Plant |
| 09-15 | Log: Transplanting, Seeding, Input, Activity, Maintenance, Observation, Harvest |

Requires the corresponding farmOS modules (land, structure, water, equipment,
plant, the log types above, and the plant_type, season and equipment_type
taxonomies). Asset names must stay unique and comma-free.

## About the values

Everything here is illustrative synthetic data, not records from any real farm.
Quantities (yields, inputs, irrigation volumes) are placeholders for demonstrating
the import structure and are not agronomic benchmarks.
