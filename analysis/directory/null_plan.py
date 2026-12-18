"""The constants of `docs/preregistration-null-benchmark.md`, which is the
document; `tests/test_null.py` reads it and checks these against it."""
import datetime as dt

SEED = 20261219
PER_KIND = 1000
POSITIONS = (100, 300, 1000)
SHARES = 10.0
START = dt.datetime(2026, 10, 5)
SPREAD_DAYS = 60
HOLD_DAYS = (1, 10)
KINDS = ("fair", "favourites", "both_sides", "disposition", "skilled")
RULED = ("fair", "favourites", "both_sides", "disposition")
PRICE = (0.05, 0.95)
FAVOURITE_PRICE = (0.90, 0.99)
SKILL_EDGE = 0.08
HIGHEST_WIN = 0.99
LARGEST_UPPER = 0.10
Z = 1.96
OUT = "data/directory/null-benchmark.json"
