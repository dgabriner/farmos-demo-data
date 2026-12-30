import csv, datetime, filecmp, json, os, shutil, sys, tempfile, unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import farmos_csv_check as fc
import select_scenario as ss

SRC = ss.DEFAULT_SRC
with open(fc.DEFAULT_RULES, encoding="utf-8") as _fh:
    RULES = json.load(_fh)
VINEYARD = {"Vineyard Block A", "Cabernet Block A", "Wine grape (Cabernet Sauvignon)", "Apply sulfur to vineyard"}
FIELD = {"Potato Field 1", "Wheat Field 1", "Russet Potatoes 2026", "Wheat 2025-26", "Harvest wheat"}


class Base(unittest.TestCase):
    def build(self, names, minimal=False):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        sel = ss.select(SRC, names, minimal)
        return d, sel, ss.write(sel, d)

    def rows(self, d):
        out = {}
        for f in os.listdir(d):
            if f.endswith(".csv"):
                with open(os.path.join(d, f), newline="", encoding="utf-8") as fh:
                    out[f] = [r["name"] for r in csv.DictReader(fh)]
        return out

    def all_names(self, d):
        return [n for v in self.rows(d).values() for n in v]

    def counts(self, exp):
        return sum(len(v) for v in exp["terms"].values()), len(exp["assets"]), len(exp["logs"])


class Scenarios(Base):
    def test_all_reproduces_original_files_byte_for_byte(self):
        d, _, exp = self.build(["all"])
        self.assertEqual(self.counts(exp), (8, 14, 21))
        names = sorted(f for f in os.listdir(SRC) if f.endswith(".csv"))
        self.assertEqual(sorted(f for f in os.listdir(d) if f.endswith(".csv")), names)
        self.assertEqual(filecmp.cmpfiles(SRC, d, names, shallow=False)[1:], ([], []))

    def test_orchard_counts_and_exclusions(self):
        d, _, exp = self.build(["orchard"])
        self.assertEqual(self.counts(exp), (5, 8, 9))
        self.assertFalse((VINEYARD | FIELD) & set(self.all_names(d)))

    def test_orchard_minimal_is_only_what_is_referenced(self):
        d, sel, exp = self.build(["orchard"], minimal=True)
        self.assertEqual(self.counts(exp), (3, 4, 5))
        self.assertEqual(set(exp["assets"]), {"Demo Farm Property", "North Orchard Block", "Almond Block 1", "Irrigation Pump 1"})
        self.assertNotIn("farm_structure", exp["modules"])
        self.assertNotIn("farm_seeding", exp["modules"])

    def test_combined_is_union_without_duplicates(self):
        d, _, exp = self.build(["orchard", "vineyard"])
        self.assertEqual(self.counts(exp), (6, 10, 13))
        names = self.all_names(d)
        self.assertEqual(len(names), len(set(names)), "duplicate record in combined selection")
        d1, _, _ = self.build(["orchard"])
        d2, _, _ = self.build(["vineyard"])
        self.assertEqual(set(names), set(self.all_names(d1)) | set(self.all_names(d2)))
        self.assertTrue(set(self.all_names(d1)) & set(self.all_names(d2)), "scenarios should share records")
        self.assertFalse(FIELD & set(names))

    def test_selection_order_does_not_matter(self):
        a, _, _ = self.build(["orchard", "vineyard"])
        b, _, _ = self.build(["vineyard", "orchard"])
        self.assertEqual(self.rows(a), self.rows(b))

    def test_source_is_not_modified_and_rows_keep_order(self):
        before = {f: open(os.path.join(SRC, f), "rb").read() for f in os.listdir(SRC)}
        d, _, _ = self.build(["orchard", "vineyard"])
        self.assertEqual(before, {f: open(os.path.join(SRC, f), "rb").read() for f in os.listdir(SRC)})
        land = self.rows(d)["04_assets_land.csv"]
        self.assertEqual(land[0], "Demo Farm Property", "parent must still precede its children")

    def test_every_selection_passes_strict_static_check(self):
        for names, minimal in [(["orchard"], False), (["orchard"], True), (["orchard", "vineyard"], False),
                               (["vineyard"], False), (["field-crops"], False), (["all"], False)]:
            d, _, _ = self.build(names, minimal)
            rep = fc.check(d, RULES, datetime.date(2026, 12, 30))
            self.assertEqual(rep.render(), [], f"{names} minimal={minimal}")

    def test_unknown_scenario_and_missing_seed(self):
        with self.assertRaises(ss.SelectError):
            ss.select(SRC, ["nope"])
        old = ss.SCENARIOS["orchard"]
        ss.SCENARIOS["orchard"] = ["No Such Asset"]
        self.addCleanup(ss.SCENARIOS.__setitem__, "orchard", old)
        with self.assertRaises(ss.SelectError):
            ss.select(SRC, ["orchard"])

    def test_broken_reference_is_an_error_not_a_skip(self):
        src = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, src)
        shutil.copytree(SRC, src, dirs_exist_ok=True)
        p = os.path.join(src, "07_assets_equipment.csv")
        text = open(p, encoding="utf-8").read().replace(",Irrigation pump\n", ",Missing type\n")
        open(p, "w", encoding="utf-8", newline="").write(text)
        with self.assertRaisesRegex(ss.SelectError, "Missing type"):
            ss.select(src, ["orchard"])

    def test_expected_json_relationships(self):
        _, _, exp = self.build(["orchard", "vineyard"])
        self.assertEqual(exp["assets"]["Cabernet Block A"]["plant_type"], "Wine grape (Cabernet Sauvignon)")
        self.assertEqual(exp["assets"]["North Orchard Block"]["parents"], ["Demo Farm Property"])
        self.assertEqual(exp["logs"]["Apply sulfur to vineyard"]["equipment"], ["Air-Blast Sprayer"])
        self.assertIn("farm_plant", exp["modules"])


if __name__ == "__main__":
    unittest.main()
