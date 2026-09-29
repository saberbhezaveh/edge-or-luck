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
