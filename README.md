# MonkScore Track Record

[MonkStreet](https://monk.st) gives each stock a score from 0 to 100. We call this score the MonkScore.

Each quarter, we put all US stocks with a MonkScore of 90 or more into one portfolio. Subscribers see this list on [MonkStreet](https://monk.st) on the first morning of the quarter. Before the first trading session of the quarter, we publish a fingerprint of the list here. When the quarter ends, we publish the list and its result here.

[METHODOLOGY.md](METHODOLOGY.md) gives the full rules.

## Results

We compare the portfolio in two ways:

1. All picks against all US stocks of $300M or more.
2. The picks in the S&P 500 against all S&P 500 stocks.

Each stock has the same weight. Each return starts at the first open of the quarter and stops at the last close. Returns include dividends. Returns do not include trading costs.

The top row shows the current quarter. Until the quarter ends, this row shows only the fingerprint of the list.

The script [`scripts/evaluate.py`](scripts/evaluate.py) calculates all numbers again from the files in this repository. The benchmark numbers are the exception: we calculate them from public market data.

<!-- results:start -->
**All picks against all US shares of $300M or more**

| Portfolio | Chosen | Fingerprint | Revealed | Picks | Return | Benchmark companies | Benchmark return | Excess | Note |
|---|---|---|---|---|---|---|---|---|---|
| 2027-Q1 | 2027-01-01 | [`f5c6589f`](seals/2027-Q1.seal) | due 2027-04-01 | - | - | - | - | - | - |
| [2026-Q4](results/2026-Q4.csv) | 2026-10-01 | [`53415ce3`](seals/2026-Q4.seal) | 2027-01-01 | 350 | +0.07% | 3337 | -5.31% | +5.37% | - |

**Picks in the S&P 500 against the S&P 500 (equal weight)**

| Portfolio | Chosen | Fingerprint | Revealed | Picks | Return | Benchmark companies | Benchmark return | Excess | Note |
|---|---|---|---|---|---|---|---|---|---|
| 2027-Q1 | 2027-01-01 | [`f5c6589f`](seals/2027-Q1.seal) | due 2027-04-01 | - | - | - | - | - | - |
| [2026-Q4](results/2026-Q4.csv) | 2026-10-01 | [`53415ce3`](seals/2026-Q4.seal) | 2027-01-01 | 110 | -0.41% | 503 | +3.11% | -3.52% | - |

Since launch, all picks: $1 is now $1.00. In all US shares of $300M or more: $0.95. Quarters won: 1 of 1.

Since launch, picks in the S&P 500: $1 is now $1.00. In the S&P 500 (equal weight): $1.03. Quarters won: 0 of 1.

![Growth of $1 for each comparison, at equal weight, one point for each closed quarter](results/equity.svg)
<!-- results:end -->

## Check us

Use these commands in a copy of this repository. Change `2026-Q4` to the quarter that you check.

```
sha256sum picks/2026-Q4.csv                                    # the result must be equal to sha256= in seals/2026-Q4.seal
ots verify seals/2026-Q4.seal.ots                              # checks the date proof (OpenTimestamps)
git log --diff-filter=D --oneline -- picks/ seals/ results/   # the result must be empty
python scripts/evaluate.py                                     # calculates the numbers again; the result must be OK
```

On Windows, use `Get-FileHash -Algorithm SHA256 picks\2026-Q4.csv`. Use the original file. Do not use a copy that a spreadsheet saved again. The GitHub release of each quarter also has its seal and its proof.

## Limits of this record

- We say that a MonkScore of 90 or more selects better stocks. We do not say that this list does better than a standard S&P 500 index fund. That fund gives each company a weight by its size.
- Real returns are lower. We do not subtract trading costs or taxes. Also, it is difficult to hold about 350 stocks in equal amounts.
- The S&P 500 comparison includes only the picks that are in the S&P 500. This is approximately one third of the picks.
- One quarter does not prove a result. Look at the results over many years.

---

**Conflict of interest:** MonkStreet sells access to these lists. The founder of MonkStreet can own some of these stocks.

If you find an error, write to [methodology@monk.st](mailto:methodology@monk.st). We record each correction in [ERRATA.md](ERRATA.md).

This is not investment advice. Read the [disclaimers](METHODOLOGY.md#disclaimers).
