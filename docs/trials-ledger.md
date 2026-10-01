# Trials ledger

Every search ever run against this data, and how many combinations it
tried. Append-only, by hand and by `analysis/robustness.py`. The count is
cumulative across sessions on purpose: the bar a finding must clear rises
with how much has been looked at in total, not with how much one afternoon
looked at. A search that found nothing still belongs here -- leaving it out
is how twenty trials get reported as one.

| when (UTC) | combinations | best seen | commit | what was searched |
|---|---|---|---|---|
| 2026-09-29T17:56:59.504Z | 56 | +3.150 | 228bd8e88eb8+dirty | sweep_report over the 2-year cache: 7 candidate columns cut into levels |
| 2026-09-29T17:57:00.503Z | 12 | +3.530 | 228bd8e88eb8+dirty | ad-hoc interaction cuts in the shell (setup x signal, hour x signal) before they were folded into the module |
| 2026-09-29T17:57:01.498Z | 56 | +2.180 | 228bd8e88eb8+dirty | sweep_report over the 5-year cache, 47 symbols: the same 7 columns |
| 2026-09-29T18:33:43.235Z | 150 | +3.980 | e57fe5ba6193+dirty | structural grid: horizon x target x stop, pre-registered in docs/structure-search.md |
| 2026-10-01T04:47:37.117Z | 9 | +1.380 | 7c88384293b0+dirty | entry style as a discriminator: does a resting entry beat a crossing one? (gross R) — Arose from the cost work -- the entry's style turned out to be a property of the trade, not a setting (60.7% cross, 39.3% rest). Passive minus aggressive +0.0310 R, two-way t +1.38, per-symbol t +1.70, 95% [-0.013, +0.075]. Struck me because it is CONSISTENT where the dead structural wall was not: LONG +0.0306 against SHORT +0.0320, first half +0.0299 against second +0.0321. Consistency is not magnitude. BELOW THE BAR. Reported, not acted on. |
