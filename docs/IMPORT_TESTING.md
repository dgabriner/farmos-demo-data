# Import testing: what was run, and what was not

## Static validation

`farmos_csv_check.py` (Python stdlib) checks encoding, columns, required values, commas in
names, term/asset/equipment references and their order, and date/number validity, using rules
read from the farmOS 4.x importer source (`rules/farmos-4x.json`, farmOS commit `c5c2b59`).
Result on the dataset: 0 errors, 0 warnings (also with `--strict`). 42 unit tests pass (32 for the checker, 10 for the experimental scenario selector).
This is not proof that an import succeeds.

## Import test (CI)

`.github/workflows/ci.yml`, job `import`, on a GitHub-hosted `ubuntu-latest` runner:

- Image `farmos/farmos:4.x` (a moving tag). Passing runs pulled digest
  `sha256:ef2f4253f5ba79f75d8a853ffca609518be487a1c0dc3561efe9f174e9749298` (2026-12-28, in the
  author's private working repo) and `sha256:a4414955649d669ac088369390c8815069b6ff0aa1282f6e963063bf1adca7a1`
  (2026-12-30, first run of this repository).
- Fresh site from `drush site-install` on SQLite; the modules listed in IMPORT.md enabled.
- Each CSV imported with the matching `csv_taxonomy_term:*` / `csv_asset:*` / `csv_log:*`
  migration, as farmOS's own tests do.
- Pass criteria: every migration succeeds, imported rows equal CSV rows with no migration
  messages, 14 assets and 21 logs exist, no log lacks an asset.
- Result: all 15 files passed; plants resolved to their fields.
- The first run **failed** and found a real defect (missing `crop family` column on
  plant_type terms), now fixed in the data and the checker's rules.

## Experimental scenario imports

On the branch `experiment/modular-orchard-scenario`, CI also imports three selections (orchard,
orchard minimal, orchard + vineyard) into separate fresh containers and compares the database
with an expected list. Results and limits: [MODULAR_POC.md](MODULAR_POC.md).

## Not done

- Import through the farm_demo module (this repository's CSVs are not wired into it).
- MySQL/MariaDB and PostgreSQL (only SQLite was used).
- A tagged farmOS release (`4.x` is a moving tag; the digest above is the one tested).
- Re-import behavior (whether a second import duplicates records).
- Review by farmOS maintainers. Agronomic realism is not tested ([review](DATASET_REVIEW.md)).
- A GitLab CI job on drupal.org, where farm_demo lives; this GitHub Actions workflow only
  serves this repository.
