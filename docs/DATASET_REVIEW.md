# Realism review: California diversified farm dataset

Status: review only; the CSVs are unchanged. This is a self-review by the dataset's author, not a maintainer review. Figures below are approximate agronomic
estimates from general knowledge and have NOT been checked against a source;
please correct them from practical experience. All dataset values are
illustrative synthetic values, not data from any real farm.

The dataset has no acreage, so per-acre figures assume typical spacing/rates:
640 almond trees at ~100/ac is ~6 ac; 1,800 vines at ~1,100/ac is ~1.6 ac;
5,000 lb seed potatoes at ~2,000 lb/ac is ~2.5 ac; 3,000 lb wheat seed at
~110 lb/ac is ~27 ac.

| Area | Finding | Assessment |
|---|---|---|
| Perennial establishment | Almonds planted 2021-02-15 (bare-root, dormant season); vines 2022-03-15; harvests in 2026 | Realistic timing and bearing age |
| Seasonal crops | Wheat sown 2025-11-20, harvested 2026-06-10; potatoes planted 2026-03-10, harvested 2026-07-20 | Realistic windows |
| Equipment/maintenance | Sprayer calibrated 04-20 before the 04-25 spray; pump serviced 05-20 before summer irrigation | Coherent. Gaps: tractor and harvest equipment never referenced by field logs |
| Grape yield | 38 tons from ~1.6 ac (~23 t/ac) | Too high, probably 3-5x; ~6-10 tons would be plausible |
| Potato yield | 180,000 lb from ~2.5 ac (~720 cwt/ac) | High, roughly 2x typical; ~100,000 lb more plausible |
| Wheat / almond yield | ~55 bu/ac wheat; 52,000 lb in-shell almonds from ~6 ac | Plausible to somewhat low (wheat) / somewhat high (almond) |
| Sulfur input | 250 lb on ~1.6 ac (~155 lb/ac) | Far too high for a spray, order of 5-10 lb/ac |
| Irrigation per event | Almond ~2.6 in, vineyard ~2.8 in, potato ~4.4 in, wheat ~0.3 in | Inconsistent: vineyard/potato too heavy, wheat too light; one event per crop is not a season |
| Units | gal, lbs, tons, trees, vines, hours, % | Consistent per measure except harvest weight mixes lbs and tons |
| Plant status | Harvested annual crops are not archived | Minor, importer supports an `archived` column |

Suggested fixes if the dataset proceeds (not done, so the validated CSVs stay as they were):
add per-field acreage in notes, rescale yields/inputs/irrigation to it, use lbs
for all harvests, add 2-3 more irrigation events per crop only if maintainers
want fuller seasons, and reference the tractor in at least one log.
