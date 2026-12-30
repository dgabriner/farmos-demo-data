import datetime, io, json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import farmos_csv_check as fc

with open(fc.DEFAULT_RULES, encoding="utf-8") as _fh:
    RULES = json.load(_fh)
TODAY = datetime.date(2026, 12, 27)

VALID = {
    "01_terms_plant_type.csv": "name,description,crop family\nAlmond,Tree nut,\n",
    "02_terms_equipment_type.csv": "name\nTractor\n",
    "03_assets_land.csv": "name,parents,land type\nHome,,property\nNorth Block,Home,field\n",
    "04_assets_equipment.csv": "name,equipment type\nTractor 1,Tractor\n",
    "05_assets_plant.csv": "name,plant type\nAlmond Block,Almond\n",
    "06_logs_transplanting.csv": "timestamp,name,assets,locations,quantity,quantity units,quantity measure,is movement\n2021-02-15,Plant,Almond Block,North Block,10,trees,count,true\n",
    "07_logs_harvest.csv": "timestamp,name,assets,locations,equipment,status\n2026-08-28,Harvest,Almond Block,North Block,Tractor 1,done\n",
}


class Base(unittest.TestCase):
    def run_check(self, files, **kw):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        data = dict(VALID); data.update(files)
        for n, c in data.items():
            if c is None:
                continue
            with open(os.path.join(d, n), "wb") as f:
                f.write(c if isinstance(c, bytes) else c.encode("utf-8"))
        return fc.check(d, RULES, TODAY, **kw)

    def msgs(self, rep, sev=None):
        return [(f, r, s, m) for f, r, s, m in rep.items if sev in (None, s)]

    def assertHas(self, rep, file, row, sev, fragment):
        hits = [i for i in rep.items if i[0] == file and i[1] == row and i[2] == sev and fragment in i[3]]
        self.assertTrue(hits, f"expected {sev} {file}:{row} containing {fragment!r}; got {rep.render()}")


class ValidData(Base):
    def test_valid_dataset_has_no_issues(self):
        self.assertEqual(self.run_check({}).render(), [])


class Formatting(Base):
    def test_invalid_utf8(self):
        rep = self.run_check({"01_terms_plant_type.csv": b"name\n\xff\xfe\n"})
        self.assertHas(rep, "01_terms_plant_type.csv", 2, fc.ERROR, "not valid UTF-8")

    def test_bom_warning(self):
        rep = self.run_check({"02_terms_equipment_type.csv": b"\xef\xbb\xbfname\nTractor\n"})
        self.assertHas(rep, "02_terms_equipment_type.csv", 1, fc.WARNING, "BOM")

    def test_ragged_row(self):
        rep = self.run_check({"03_assets_land.csv": "name,parents,land type\nHome,,property\nNorth Block,Home\n"})
        self.assertHas(rep, "03_assets_land.csv", 3, fc.ERROR, "2 cells but header has 3")

    def test_plant_type_requires_crop_family_column(self):
        rep = self.run_check({"01_terms_plant_type.csv": "name,description\nAlmond,Tree nut\n"})
        self.assertHas(rep, "01_terms_plant_type.csv", 1, fc.ERROR, "column 'crop family' must be present")

    def test_duplicate_header(self):
        rep = self.run_check({"01_terms_plant_type.csv": "name,name\nAlmond,Almond\n"})
        self.assertHas(rep, "01_terms_plant_type.csv", 1, fc.ERROR, "duplicate column headers")

    def test_unknown_file_name(self):
        rep = self.run_check({"zz_notes.csv": "a\n1\n"})
        self.assertHas(rep, "zz_notes.csv", 0, fc.ERROR, "name does not match")


class RequiredAndValues(Base):
    def test_missing_required_column(self):
        rep = self.run_check({"06_logs_transplanting.csv": "name,assets\nPlant,Almond Block\n"})
        self.assertHas(rep, "06_logs_transplanting.csv", 1, fc.ERROR, "required column 'timestamp'")

    def test_empty_required_value(self):
        rep = self.run_check({"05_assets_plant.csv": "name,plant type\nAlmond Block,\n"})
        self.assertHas(rep, "05_assets_plant.csv", 2, fc.ERROR, "required value 'plant type' is empty")

    def test_invalid_calendar_date(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets\n2026-02-30,Harvest,Almond Block\n"})
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.ERROR, "not a real calendar date")

    def test_non_iso_date_is_only_a_warning(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets\nAug 28 2026,Harvest,Almond Block\n"})
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.WARNING, "strtotime")
        self.assertEqual(rep.count(fc.ERROR), 0)

    def test_future_date_warning(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets\n2027-01-01,Harvest,Almond Block\n"})
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.WARNING, "after 2026-12-27")

    def test_non_numeric_quantity(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets,quantity,quantity units\n2026-08-28,H,Almond Block,lots,lbs\n"})
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.ERROR, "not numeric")

    def test_enum_values_are_warnings(self):
        rep = self.run_check({"03_assets_land.csv": "name,land type\nHome,farmland\n"})
        self.assertHas(rep, "03_assets_land.csv", 2, fc.WARNING, "'land type' value 'farmland'")


class IdentifiersAndReferences(Base):
    def test_comma_in_name(self):
        rep = self.run_check({"03_assets_land.csv": 'name,land type\n"Field, North",field\n'})
        self.assertHas(rep, "03_assets_land.csv", 2, fc.ERROR, "contains a comma")

    def test_duplicate_asset_name_case_insensitive(self):
        rep = self.run_check({"03_assets_land.csv": "name,land type\nHome,property\nhome,field\n"})
        self.assertHas(rep, "03_assets_land.csv", 3, fc.WARNING, "duplicates 03_assets_land.csv:2")

    def test_missing_asset_reference(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets\n2026-08-28,Harvest,Ghost Block\n"})
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.ERROR, "'Ghost Block' that is not defined")

    def test_external_refs_can_be_downgraded(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets\n2026-08-28,Harvest,Ghost Block\n"}, allow_external=True)
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.WARNING, "'Ghost Block'")

    def test_missing_taxonomy_reference(self):
        rep = self.run_check({"05_assets_plant.csv": "name,plant type\nAlmond Block,Pistachio\n"})
        self.assertHas(rep, "05_assets_plant.csv", 2, fc.ERROR, "term in 'plant_type' 'Pistachio'")

    def test_import_order_term_defined_later(self):
        # Plant type terms moved after the plant assets that need them.
        files = {"01_terms_plant_type.csv": None, "09_terms_plant_type.csv": "name\nAlmond\n"}
        rep = self.run_check(files)
        self.assertHas(rep, "05_assets_plant.csv", 2, fc.ERROR, "defined later at 09_terms_plant_type.csv:2")

    def test_parent_defined_later_in_same_file(self):
        rep = self.run_check({"03_assets_land.csv": "name,parents,land type\nNorth Block,Home,field\nHome,,property\n"})
        self.assertHas(rep, "03_assets_land.csv", 2, fc.ERROR, "defined later at 03_assets_land.csv:3")

    def test_equipment_reference_must_be_equipment(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets,equipment\n2026-08-28,H,Almond Block,North Block\n"})
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.ERROR, "a land asset")


class FixHints(Base):
    """Messages should say how to fix the problem, based on how the importer matches text."""

    def test_misspelled_required_column_says_rename(self):
        # 'crop_family' (underscore) is a typical misspelling of the importer column 'crop family'.
        rep = self.run_check({"01_terms_plant_type.csv": "name,crop_family\nAlmond,\n"})
        self.assertHas(rep, "01_terms_plant_type.csv", 1, fc.ERROR, "Fix: rename your column 'crop_family' to 'crop family'")
        self.assertHas(rep, "01_terms_plant_type.csv", 1, fc.WARNING, "rename it to 'crop family'")

    def test_missing_column_says_add_header(self):
        rep = self.run_check({"01_terms_plant_type.csv": "name\nAlmond\n"})
        self.assertHas(rep, "01_terms_plant_type.csv", 1, fc.ERROR, "Fix: add a 'crop family' header to row 1")

    def test_wrong_case_required_header(self):
        rep = self.run_check({"05_assets_plant.csv": "Name,plant type\nAlmond Block,Almond\n"})
        self.assertHas(rep, "05_assets_plant.csv", 1, fc.ERROR, "Fix: rename your column 'Name' to 'name'")

    def test_unrelated_unknown_column_lists_valid_columns(self):
        rep = self.run_check({"02_terms_equipment_type.csv": "name,zzzz\nTractor,x\n"})
        self.assertHas(rep, "02_terms_equipment_type.csv", 1, fc.WARNING, "Valid columns:")
        self.assertEqual(rep.count(fc.ERROR), 0)

    def test_misspelled_asset_reference_suggests_name(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets\n2026-08-28,H,Almond Blok\n"})
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.ERROR, "did you mean 'Almond Block'?")

    def test_misspelled_term_reference_suggests_name(self):
        rep = self.run_check({"05_assets_plant.csv": "name,plant type\nAlmond Block,Almnd\n"})
        self.assertHas(rep, "05_assets_plant.csv", 2, fc.ERROR, "did you mean 'Almond'?")

    def test_unrelated_missing_reference_mentions_external_flag(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets\n2026-08-28,H,Zzz\n"})
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.ERROR, "--allow-external-refs")

    def test_fixture_directory_end_to_end(self):
        import contextlib
        fixture = os.path.join(os.path.dirname(__file__), "fixtures", "invalid_typos")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = fc.main([fixture, "--today", "2026-12-27"])
        text = out.getvalue()
        self.assertEqual(code, 1)
        for fragment in ("01_terms_plant_type.csv:1: ERROR", "rename your column 'crop_family' to 'crop family'",
                         "03_assets_plant.csv:1: ERROR: required column 'name' is missing",
                         "04_logs_harvest.csv:2: ERROR: 'locations' references asset 'North Blok'",
                         "did you mean 'North Block'?"):
            self.assertIn(fragment, text)


class Heuristics(Base):
    def test_log_before_planting(self):
        rep = self.run_check({"07_logs_harvest.csv": "timestamp,name,assets\n2020-01-01,Harvest,Almond Block\n"})
        self.assertHas(rep, "07_logs_harvest.csv", 2, fc.WARNING, "[heuristic] log dated 2020-01-01 precedes")

    def test_plant_without_planting_log(self):
        rep = self.run_check({"06_logs_transplanting.csv": None})
        self.assertHas(rep, "05_assets_plant.csv", 2, fc.WARNING, "no seeding/transplanting log")


if __name__ == "__main__":
    unittest.main()
