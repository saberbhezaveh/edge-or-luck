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
        # Wording that differs by venue, so no post says crypto about a
        # prediction market or the other way round.
        "records": "crypto trading records",
        "tag": "#Crypto",
        "first_look": True,
        "plan_doc": "docs/preregistration-directory.md",
        "zero": "<b>The spread is taken as zero and one version is "
                "assumed.</b>",
        "steps": """<li><b>Listen.</b> {minutes} minutes of the public stream of {coin} trades on
Hyperliquid, opening at {opened} UTC.</li>
<li><b>Take.</b> The first {taken} distinct addresses, in order of
appearance. No leaderboard.</li>
<li><b>Fetch.</b> {days} days of fills and funding for each, both public.</li>
<li><b>Set aside.</b> {thin} had fewer than {fewest} fills. That is about
size, never about profit. {usable} were left.</li>
<li><b>Inspect.</b> {read} of those {usable} were read end to end through the
ten lines below.</li>
<li><b>Count.</b> Only counts are kept; the records exist for the length of
the run and are then discarded.</li>""",
        "seen": "We took the first {taken} wallets seen trading {coin} in a "
                "ten-minute window and read {days} days of their public "
                "trades and funding payments.",
        "where": "{name}'s public API ({host}): the live stream of {coin} "
                 "trades, and for each wallet it showed, that wallet's own "
                 "public fills and funding payments. No account, key or "
                 "purchase is involved, and no address is kept.",
        "did": "A ten-minute window of the public {coin} trades stream on "
               "{name} gave us {taken} distinct addresses, in order of "
               "appearance. No leaderboard. For each we fetched {days} days "
               "of fills and funding payments, both public. {thin} had fewer "
               "than {fewest} fills and were set aside, which is about size "
               "and never about profit. That left {usable}, and {read} of "
               "them were read end to end. Each went through the same "
               "ten-line inspection a submitted record gets.",
        "chart_foot": "Public Hyperliquid records, read end to end. {taken} "
                      "addresses taken, {thin} set aside as too small.",
        "trend_foot": "Public Hyperliquid records. The first look is the 25 "
                      "read in October 2026, before the weekly runs began.",
    },
    "hip3": {
        "name": "Hyperliquid",
        "host": "api.hyperliquid.xyz",
        "short": "Data: Hyperliquid's public API.",
        "medium": "Data: Hyperliquid's public API (wallet trades and "
                  "funding payments).",
        "records": "trading records in Hyperliquid's builder-deployed markets",
        "tag": "#Stocks",
        "first_look": False,
        "plan_doc": "docs/preregistration-directory-hip3.md",
        "zero": "<b>The spread is taken as zero and one version is "
                "assumed.</b>",
        "steps": """<li><b>Listen.</b> {minutes} minutes of the public trade stream of the five busiest
builder-deployed markets ({coin}), opening at {opened} UTC. The five are the
largest by the venue's own trailing 24-hour traded value at that moment.</li>
<li><b>Take.</b> The first {taken} distinct addresses, in order of
appearance. No leaderboard.</li>
<li><b>Fetch.</b> {days} days of fills and funding for each, both public.</li>
<li><b>Set aside.</b> {thin} had fewer than {fewest} fills. That is about
size, never about profit. {usable} were left.</li>
<li><b>Inspect.</b> {read} of those {usable} were read end to end through the
ten lines below.</li>
<li><b>Count.</b> Only counts are kept; the records exist for the length of
the run and are then discarded.</li>""",
        "seen": "We took the first {taken} wallets seen trading in the five "
                "busiest builder-deployed markets in a ten-minute window and "
                "read {days} days of their public trades and funding "
                "payments.",
        "where": "{name}'s public API ({host}): the live trade stream of the "
                 "five busiest builder-deployed markets ({coin}), and for "
                 "each wallet it showed, that wallet's own public fills and "
                 "funding payments. No account, key or purchase is involved, "
                 "and no address is kept.",
        "did": "A ten-minute window of the public trade stream of the five "
               "busiest builder-deployed markets on {name} ({coin}) gave us "
               "{taken} distinct addresses, in order of appearance. No "
               "leaderboard. For each we fetched {days} days of fills and "
               "funding payments, both public. {thin} had fewer than "
               "{fewest} fills and were set aside, which is about size and "
               "never about profit. That left {usable}, and {read} of them "
               "were read end to end. Each went through the same ten-line "
               "inspection a submitted record gets.",
        "chart_foot": "Public Hyperliquid records in builder-deployed "
                      "markets, read end to end. {taken} addresses taken, "
                      "{thin} set aside as too small.",
        "trend_foot": "Public Hyperliquid records in builder-deployed "
                      "markets, run by run.",
    },
    "polymarket": {
        "name": "Polymarket",
        "host": "data-api.polymarket.com",
        "short": "Data: Polymarket's public API.",
        "medium": "Data: Polymarket's public API (wallet trades in "
                  "prediction markets).",
        "records": "prediction-market trading records",
        "tag": "#PredictionMarkets",
        "first_look": False,
        "plan_doc": "docs/preregistration-directory-polymarket.md",
        "assumptions": (
            "The trading fee is taken as zero and one version of the idea is "
            "assumed, the kindest possible pricing: a record that fails "
            "anyway fails even then, but one that clears has not been shown "
            "to clear at the fee it really paid."),
        "not_done": (
            "No address or name is attached to any individual record, and "
            "none is kept: the feed's display names, pictures and "
            "biographies are discarded the moment they arrive. Nobody is "
            "followed from one week to the next."),
        "zero": "<b>The trading fee is taken as zero and one version is "
                "assumed.</b>",
        "steps": """<li><b>Listen.</b> {minutes} minutes of the venue's public trade feed,
opening at {opened} UTC.</li>
<li><b>Take.</b> The first {taken} distinct wallets, in order of
appearance. No leaderboard. Display names, pictures and biographies that the
feed carries are discarded on arrival.</li>
<li><b>Fetch.</b> {days} days of trades and activity for each, both public,
and how each market resolved. Nothing before 1 October 2026 is read.</li>
<li><b>Set aside.</b> {thin} had fewer than {fewest} trades and {large} had
too many to read in one run. That is about size, never about profit.
{usable} were left.</li>
<li><b>Inspect.</b> {read} of those {usable} were read end to end through the
ten lines below.</li>
<li><b>Count.</b> Only counts are kept; the records exist for the length of
the run and are then discarded.</li>""",
        "seen": "We took the first {taken} wallets seen on the public trade "
                "feed in a ten-minute window and read {days} days of their "
                "public trades and activity, back to no earlier than 1 "
                "October 2026. Wallets with more than 100,000 trades in that span, "
                "usually bots and market makers, are set aside for size, "
                "never for results; this run set aside {large}.",
        "where": "{name}'s public API ({host}): the venue's own trade feed, "
                 "and for each wallet it showed, that wallet's own public "
                 "trades and activity, plus how each market resolved. No "
                 "account, key or purchase is involved, and no address, "
                 "name or profile is kept.",
        "did": "A ten-minute window of the public trade feed on {name} gave "
               "us {taken} distinct wallets, in order of appearance. No "
               "leaderboard. For each we fetched {days} days of trades and "
               "activity, all public. {thin} had fewer than {fewest} trades "
               "and {large} had too many to read in one run; both are about "
               "size and never about profit. That left {usable}, and {read} "
               "of them were read end to end. Each went through the same "
               "ten-line inspection a submitted record gets, with the "
               "venue's trading fee taken as zero.",
        "chart_foot": "Public Polymarket records, read end to end. {taken} "
                      "wallets taken, {thin} set aside as too small.",
        "trend_foot": "Public Polymarket records. This venue has no first "
                      "look: the series starts at its first run.",
    },
}


def source(entry) -> dict:
    """The source of an entry's records. An unknown source is an error, not a
    silent omission: a post without its data source must not go out."""
    return SOURCES[entry["source"]]
