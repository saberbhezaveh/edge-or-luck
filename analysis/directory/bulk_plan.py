"""The pre-registered plan for the bulk directory, as constants.

`docs/preregistration-directory-bulk.md` is the document; this is the half of
it that a program has to agree with, and `tests/test_bulk.py` reads the
document and checks these against it. Nothing here is a tunable: a
pre-registered number that can be edited without a commit is not
pre-registered.
"""
from analysis.directory import plan

SOURCE = "hyperliquid_bulk"

#: Hydromancer's Reservoir archive of Hyperliquid's own perpetual fills, one
#: Parquet file per UTC day. Licence CC BY 4.0, requester pays.
BUCKET = "hydromancer-reservoir"
REGION = "ap-northeast-1"
DAY_FILE = ("s3://hydromancer-reservoir/by_dex/hyperliquid/fills/perp/all/"
            "date={day}/fills.parquet")
CREDIT = "Hydromancer Reservoir (CC BY 4.0)"

#: The only columns downloaded.
COLUMNS = ("address", "coin", "price", "size", "side", "timestamp",
           "direction", "fee", "is_liquidation")

#: The archive starts on 28 July 2025, so July is skipped.
FIRST_MONTH = "2025-08"

#: A wallet below this many perpetual fills in the month is not a record. The
#: weekly directory's floor, kept rather than tuned.
FEWEST_FILLS = plan.FEWEST_FILLS

#: A wallet above this many fills in the month is set aside, for size.
SET_ASIDE_ABOVE = 100_000

#: Wilson interval, and the fewest passers for the persistence sentence.
WILSON_Z = plan.WILSON_Z
FEWEST_PASSERS = 30

#: Refuse to start if the columns to be read exceed this, in gigabytes.
BYTES_BUDGET_GB = {"backfill": 70, "monthly": 12}

#: The check on the source.
CHECK_WALLETS = 20
CHECK_MATCH_AT_LEAST = 19
CHECK_MOST_FILLS = 2000

#: The cadence the workflow commits to.
CADENCE = "monthly, the first Saturday at 14:00 UTC"

SPREAD = plan.SPREAD
VARIANTS = plan.VARIANTS

DOC = "docs/preregistration-directory-bulk.md"
