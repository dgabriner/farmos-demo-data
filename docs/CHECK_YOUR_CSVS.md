# Check your own CSV files before importing

`farmos_csv_check.py` is a single Python 3 file (standard library only). It needs no
Drupal, no database and no running farmOS server.

**It is a static check, not an import test.** It catches common mistakes that make the
farmOS CSV importers fail or skip rows. A clean result does not guarantee that the import
will succeed; only importing into farmOS can show that.

## 1. Put your files in one folder, named in import order

The checker reads the importer type from the file name and checks files in name order,
which is also the order you should import them (terms, then assets, then logs):

```
my-farm/
  01_terms_plant_type.csv        NN_terms_<vocabulary>.csv
  02_assets_land.csv             NN_assets_<type>.csv
  03_assets_plant.csv
  04_logs_harvest.csv            NN_logs_<type>.csv
```

These names are this tool's convention. farmOS itself does not care what the files are
called; you choose the importer in the farmOS UI.

## 2. Run it

```
python farmos_csv_check.py my-farm
```

Add `--allow-external-refs` if some assets or terms your files refer to already exist in
farmOS (they are then reported as warnings instead of errors). Add `--strict` to exit
non-zero on warnings too.

## 3. Read the result

Each line is `file:row: ERROR|WARNING: message`; row 1 is the header. Errors are problems
the importer would fail on or skip a row for. Warnings are things worth a look that the tool
cannot be sure about. Messages that start with `Fix:` say what to change. Example, from
`tests/fixtures/invalid_typos`:

```
01_terms_plant_type.csv:1: ERROR: column 'crop family' must be present (blank cells are fine); ... Fix: rename your column 'crop_family' to 'crop family'.
04_logs_harvest.csv:2: ERROR: 'locations' references asset 'North Blok' that is not defined in this dataset ... Fix: check the spelling; did you mean 'North Block'?
```

Fix the errors, run it again, then import the files in file-name order.

## What it does and does not check

Checks: required and misspelled column headers, empty required values, dates and
numbers, duplicate names, and references to assets or terms that are missing, misspelled or
defined in a later file. The rules come from the farmOS 4.x CSV importer source
(`rules/farmos-4x.json`, each rule cites its source).

Does not check: anything that depends on the state of your farmOS server (permissions,
existing records, custom fields or modules), geometry values, or the importer's own
validation. Other farmOS versions may differ.
