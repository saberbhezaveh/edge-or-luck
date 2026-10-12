# Does the product's engine give the numbers the research gave?

**Yes, for every quantity it has a counterpart for.** Seven measured forms, six
traded quantities each, worst relative disagreement **1.28e-13**.

Run it:

    python analysis/reproduce_phase_8.py --strict

`--strict` exits 1 if any quantity moves by more than 1e-9. The output below is
from `cc40ae1`-plus-this-task, on the cached in-sample panel (32,961
symbol-sessions, 31 symbols, 1,064 sessions). The out-of-sample seal was not
opened: `power._assert_sealed` raises rather than trusting that.

## Why this task exists

`engine/` is a rewrite. The research measured a panel of returns; the product
has to measure a stranger's trade file. A rewrite that cannot reproduce the
thing it was rewritten from is not a rewrite, it is a second opinion of unknown
quality — and the whole claim of this product is that the numbers on the sheet
are the ones a careful researcher would get.

The check is not circular. The two paths reach the same number from different
inputs: `analysis/candidates.py` multiplies a stored return by a side, and the
engine divides a price difference by a price. The bridge
(`engine/reproduction.py`) turns each panel row into a round trip whose entry
price is `close / (1 + outcome)` — the inverse of how `power.session_rows` built
that column — and then the engine knows nothing about returns at all. A sign
error anywhere in that algebra and the means would not meet.

## The two things that are NOT the engine disagreeing

**1. The research's headline was a correlation; the product has no counterpart.**
`|r|` and its two-way t come from a signal column paired with an outcome column.
A submitted trade file has no signal column — it has trades. So `|r|` is absent
by design, and `tests/test_engine_reproduction.py` asserts that it is absent
rather than quietly compared.

**2. The engine scores NET where the research scored GROSS.** The research
reported the gross result and subtracted cost beside it; the engine subtracts it
first, because the net is the only honest number to show someone who is about to
be told their record passed. Subtracting a constant moves the mean and leaves the
standard error alone, so the engine's t is lower by exactly `cost / SE` on every
form, and the script prints that quantity so it can be checked rather than
believed.

## The one form that is not a trade

Three of the seven forms are **market-neutral**: the day's cross-sectional mean
is subtracted from the outcome. The result is not a price any exchange printed,
so for those forms the bridge reconstructs the prices from the demeaned return.
**The arithmetic reproduces and the trade is fictional**, and every such row says
so. The product will never accept a record of that shape from a customer,
because a customer submits fills.

## The output

```
panel: 32,961 symbol-sessions, 31 symbols, 1,064 sessions, in-sample only
ledger 353, so the bar for a run of 10 claims is 3.806 and an empty search of 363 looks returns 2.955

====================================================================================================
1 INTRADAY MOMENTUM   signal first_window -> outcome last_half_hour, follow, cost 1.76bp
====================================================================================================
form                                              quantity         research        engine    relative
D  top-third RANGE days                           trades       10920.000000  10920.000000    0.00e+00
                                                  gross bps       -1.026986     -1.026986    6.49e-16
                                                  gross t         -0.924207     -0.924207    8.41e-16
                                                  net bps         -2.787186     -2.787186    1.59e-16
                                                  LONG bps        -3.456144     -3.456144    1.93e-15
                                                  SHORT bps        1.523470      1.523470    4.96e-15
                                                  -> the engine scores NET: t -2.51 against the research's gross t, lower by cost/SE = 1.58

     ... market-neutral                           trades       10990.000000  10990.000000    0.00e+00
                                                  gross bps        0.168082      0.168082    1.01e-14
                                                  gross t          0.378218      0.378218    1.10e-14
                                                  net bps         -1.592118     -1.592118    1.12e-15
                                                  LONG bps         0.168205      0.168205    1.07e-13
                                                  SHORT bps        0.167960      0.167960    1.28e-13
                                                  -> prices RECONSTRUCTED from a demeaned return: the arithmetic reproduces, the trade is fictional
                                                  -> the engine scores NET: t -3.58 against the research's gross t, lower by cost/SE = 3.96

D  top-third DOLLAR-VOLUME days                   trades       10926.000000  10926.000000    0.00e+00
                                                  gross bps       -0.612088     -0.612088    1.38e-14
                                                  gross t         -0.611845     -0.611845    1.40e-14
                                                  net bps         -2.372288     -2.372288    3.74e-15
                                                  LONG bps        -2.346642     -2.346642    3.60e-15
                                                  SHORT bps        1.181231      1.181231    7.14e-15
                                                  -> the engine scores NET: t -2.37 against the research's gross t, lower by cost/SE = 1.76

     ... market-neutral                           trades       10990.000000  10990.000000    0.00e+00
                                                  gross bps        0.251235      0.251235    1.52e-14
                                                  gross t          0.674313      0.674313    1.48e-14
                                                  net bps         -1.508965     -1.508965    2.50e-15
                                                  LONG bps         0.251144      0.251144    4.93e-14
                                                  SHORT bps        0.251327      0.251327    8.02e-14
                                                  -> prices RECONSTRUCTED from a demeaned return: the arithmetic reproduces, the trade is fictional
                                                  -> the engine scores NET: t -4.05 against the research's gross t, lower by cost/SE = 4.72

====================================================================================================
3 GAP FADE   signal gap -> outcome session, fade, cost 3.33bp
====================================================================================================
form                                              quantity         research        engine    relative
A  panel, all names (correlation already counted) trades       32651.000000  32651.000000    0.00e+00
                                                  gross bps        2.161548      2.161548    1.23e-15
                                                  gross t          1.034484      1.034484    1.29e-15
                                                  net bps         -1.171391     -1.171391    2.09e-15
                                                  LONG bps         6.026566      6.026566    5.90e-16
                                                  SHORT bps       -1.165359     -1.165359    1.91e-15
                                                  -> the engine scores NET: t -0.56 against the research's gross t, lower by cost/SE = 1.60

C  panel, market-neutral                          trades       32930.000000  32930.000000    0.00e+00
                                                  gross bps        0.491537      0.491537    1.36e-15
                                                  gross t          0.425414      0.425414    7.83e-16
                                                  net bps         -2.841402     -2.841402    3.13e-16
                                                  LONG bps         0.487158      0.487158    2.28e-16
                                                  SHORT bps        0.495995      0.495995    2.57e-15
                                                  -> prices RECONSTRUCTED from a demeaned return: the arithmetic reproduces, the trade is fictional
                                                  -> the engine scores NET: t -2.46 against the research's gross t, lower by cost/SE = 2.88

D  top-third |GAP| sessions, within each name     trades       10995.000000  10995.000000    0.00e+00
                                                  gross bps        6.354604      6.354604    8.39e-16
                                                  gross t          1.341000      1.341000    8.28e-16
                                                  net bps          3.021665      3.021665    1.62e-15
                                                  LONG bps         9.127720      9.127720    5.84e-16
                                                  SHORT bps        3.774768      3.774768    1.18e-15
                                                  -> the engine scores NET: t +0.64 against the research's gross t, lower by cost/SE = 0.70


worst relative disagreement across all seven forms: 1.28e-13
Every traded quantity reproduces. The engine is the research's arithmetic, reached from prices instead of returns.
```

## Against the numbers committed in the candidate documents

Every figure printed in `docs/candidate-1-intraday-momentum.md` and
`docs/candidate-2-gap-fade.md` appears above, to the two decimals those documents
carry:

| recorded | where | engine |
|---|---|---|
| gap fade A, gross **+2.16bp**, net **−1.17bp** | candidate 2, form A | +2.161548, −1.171391 |
| gap fade A mirror, LONG **+6.03bp** / SHORT **−1.17bp** | candidate 2, form A | +6.026566 / −1.165359 |
| gap fade C, gross **+0.49bp**, net **−2.84bp** | candidate 2, form C | +0.491537, −2.841402 |
| gap fade D, gross **+6.35bp**, net **+3.02bp** | candidate 2, form D | +6.354604, +3.021665 |
| gap fade D mirror, LONG **+9.13bp** / SHORT **+3.77bp** | candidate 2, form D | +9.127720 / +3.774768 |
| momentum, range days mirror LONG **−3.46bp** / SHORT **+1.52bp** | candidate 1 | −3.456144 / +1.523470 |
| momentum, volume days mirror LONG **−2.35bp** / SHORT **+1.18bp** | candidate 1 | −2.346642 / +1.181231 |

The candidate documents' **|r|** and **two-way t** columns (−1.41, −0.79, −1.39,
−0.80, −0.71) are the correlation's, and are the quantity named above as having
no counterpart in a trade file. They are unchanged by this task and still
reproduce through `analysis/candidates.py`.

## What this does not prove

- **That the engine is right about a customer's file.** It proves the engine
  agrees with the research on this panel. The research's own cost model, day
  boundary and clustering choices are inherited wholesale — if one of them is
  wrong, both paths are wrong together and this check cannot see it.
- **Anything about the out-of-sample window.** It was not opened.
- **That a market-neutral record is inspectable.** It is not; three of these
  seven forms are priced from reconstructed prices and say so.
