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
| 2026-10-01T05:30:18.248Z | 10 | +1.330 | 96a8ad16c27f+dirty | walk-forward: four pre-registered predictions on two window geometries — Pre-registered in docs/walk-forward.md before the code existed. 10 reported statistics (P1-P4 on 126/126 and 252/252). P1 held: 0 of 10 windows clear the bar, as the arithmetic said before the run. P4 held: the go-live rule fired 0 times. P2 failed: 0 of 7 and 0 of 3 windows positive, though 0-of-7 has ~32% probability on noise so it says little alone -- what it does say is that net R is negative in every one of the 10 windows. P3 failed in opposite directions and so says nothing: the fitted grid winner carried +0.0381 R (t +1.33) at 126 days and -0.0105 (t -0.57) at 252, the two geometries DISAGREEING IN SIGN, both intervals covering zero. Counted as 10 claims, not as the 1,500 cell-window fits inside P3: the grid was pre-registered and rolling it is the mechanism of one statistic, not 1,500. Say so if that accounting is wrong. |
| 2026-10-03T21:55:38.895Z | 4 | +1.610 | c100ef8d2942+dirty | stress windows: does high VIX separate winners from losers? (gross R) — Chased because the stress table's DOLLAR figure for the high-VIX window looked good: +$1,228, more than the whole four-year loss. In gross R it is the opposite -- -0.0407 inside against +0.0123 outside, a difference of -0.0530 at two-way t -0.81 and per-symbol t -1.61, 95% [-0.181, +0.075]. BELOW THE BAR (Sidak 3.75). The dollar win was a weighting artefact, and the mirror says the rest: LONG -0.2431 (t -1.94) against SHORT +0.0169 (t +0.23) -- beta, the same thing that killed the structural wall. High-VIX sessions are falling-market sessions. Not a filter. The lesson is now a warning printed above the stress table: those rows are in dollars, and a sign there is not a sign in R. |
