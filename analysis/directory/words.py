"""Words shared by the page, the charts and the posts, so they cannot drift.

The stage names are the places a record can stop. The labels are plain; the
explanations are what the directory page prints under them. Nothing here is a
number from a run.
"""

#: (key the pipeline writes, plain label, what it means). The order is the
#: order a record passes through: the first place it can stop to the last.
STAGES = (
    ("too_little_data", "Too little data",
     "The record is too short to settle an effect of its size, however it "
     "looks."),
    ("below_luck_floor", "Below the luck floor",
     "Its result is no bigger than pure chance reaches. Not weak evidence: "
     "no evidence."),
    ("cleared_luck_below_bar", "Cleared luck, fell short elsewhere",
     "It beat the luck floor, then failed another gate or check -- costs, the "
     "mirror, clustering, one name carrying it, or the economic bar."),
    ("a line could not be read", "A line could not be read",
     "Something could not be measured at all. The sheet does not claim the "
     "record fell short; it says it could not tell."),
    ("cleared", "Passed everything",
     "Every gate and every check cleared, at zero spread. This is an upper "
     "bound, not a result."),
)

#: The one look that came before the weekly runs: 25 public records, all read,
#: none passed (docs/real-record-result.md). It starts every trend.
FIRST_LOOK = {"label": "First look", "when": "Oct 2026", "read": 25,
              "failed": 25, "cleared": 0}

#: One line under every chart and every post. The assumptions that make the
#: count of "passed" a kind upper bound.
KIND_ASSUMPTIONS = "zero spread, one version tried"


#: Where each source's records come from, in the words every post uses. A post
#: never gives a number without saying where the data came from.
SOURCES = {
    "hyperliquid": {
        "name": "Hyperliquid",
        "host": "api.hyperliquid.xyz",
        "short": "Data: Hyperliquid's public API.",
        "medium": "Data: Hyperliquid's public API (wallet trades and "
                  "funding payments).",
    },
}


def source(entry) -> dict:
    """The source of an entry's records. An unknown source is an error, not a
    silent omission: a post without its data source must not go out."""
    return SOURCES[entry["source"]]
