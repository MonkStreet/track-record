# Track Record Methodology

Version 1.4. In force from 10 December 2026. [CHANGELOG.md](CHANGELOG.md) shows all versions.
All times are New York time.

## How we select companies

Our quarterly portfolios are constructed using MonkScore® and predefined eligibility and selection criteria.

A company goes into the portfolio if it meets all four conditions on the day that we choose:

| Condition | Rule |
|---|---|
| Listing | NYSE or Nasdaq |
| Size | Market cap of $300M or more |
| Score | MonkScore of 90 or more |
| Trading | An adjusted close on at least one of the last 5 US trading days before the formation day |

We use the market cap at the close before the quarter starts. We use the live score data on [app.monk.st](https://app.monk.st) at the time that we choose. We do not rank the companies. We do not limit the number of names. We do not use a tie-break.

A new model version applies only to later portfolios.

## How we seal our selections

Each portfolio is recorded using a cryptographic fingerprint that allows anyone to verify the original selections once they are revealed.

We choose a portfolio on each formation day: 1 January, 1 April, 1 July and 1 October.

Before the 9:30 open of the first US trading day of the quarter, we publish two files:

- `seals/YYYY-QN.seal`: the SHA-256 fingerprint of `picks/YYYY-QN.csv`, the formation date, the number of names, the model version and the methodology version.
- `seals/YYYY-QN.seal.ots`: an OpenTimestamps proof of the date.

A GitHub release with the tag `YYYY-QN` also has the two files.

On the next formation day, we publish `picks/YYYY-QN.csv`. This file is byte for byte the same as the sealed file. It has only scores and identifiers. It has one row for each company, sorted by `ticker`.

We seal a portfolio only if it has 150 to 600 names. If we do not seal on the first day, we seal later. Then the portfolio starts at the first 9:30 open after the fingerprint is public, and the results show "sealed late". We never skip a quarter.

## How we calculate performance

The entry is the 9:30 open of the first US trading day of the quarter. The exit is the 16:00 close of the last US trading day of the quarter. We do not add names. We do not sell names early. We do not rebalance. The prices are adjusted for splits and dividends. We do not subtract costs.

Each company has the same weight.

- Name return = exit close / entry open - 1.
- Return = the mean of the name returns.
- Excess = return - benchmark return.
- Growth of $1 = the quarterly returns, compounded.
- Quarters won = the number of quarters with an Excess of more than zero.

| Event during the quarter | What we do | `status` |
|---|---|---|
| No event, a split or a dividend | We use the entry open and the exit close | `held` |
| Takeover for cash | We use the cash price per share. Then the money stays as cash at 0% | `cash takeover` |
| No price at the exit (other delisting, a halt, a data gap) | We use the last close. Then the money stays as cash at 0% | `trading ceased` |
| No open on the entry day | The money stays as cash at 0% until the first open | `late entry` |
| Confirmed bankruptcy, or delisting with no payment | We use zero and give the reason | `zero: <reason>` |

These rules apply in the same way to each pick and to each benchmark company. We never give a data gap a value of zero. We follow a ticker change through the ISIN.

### Results files

| File | When | Contents |
|---|---|---|
| `results/YYYY-QN.csv` | At close | One row for each pick: `ticker`, `isin`, `entry_date`, `entry_open`, `exit_date`, `exit_close`, `total_return`, `status`, `in_sp500` |
| `results/summary.csv` | At close, one new row | `portfolio`, `chosen`, `revealed`, `entry_date`, `exit_date`, `names`, `return`, `universe_names`, `universe_return`, `excess_vs_universe`, `sp500_picks`, `sp500_picks_return`, `sp500_names`, `sp500_return`, `excess_vs_sp500`, `cumulative_growth_of_1`, `cumulative_universe`, `cumulative_sp500_picks`, `cumulative_sp500`, `quarters_won_vs_universe`, `quarters_won_vs_sp500` |
| `results/equity.svg` | At close, replaced | Growth of $1, one panel for each comparison |
| `notes/YYYY-QN.md` | At reveal | A short note about the portfolio |

`scripts/evaluate.py` calculates all numbers in these files and in the README from the files in this repository. The benchmark numbers are the exception: we record them in `results/summary.csv`. We do not publish numbers for a quarter that has not ended.

After we commit them, `picks/`, `seals/*.seal` and `results/YYYY-QN.csv` never change. `results/summary.csv` only gets new rows. A `.seal.ots` proof changes one time, when Bitcoin confirms it. We correct errors in new commits and we record them in [ERRATA.md](ERRATA.md). We never force-push or rebase.

## How we calculate our benchmarks

We make two comparisons. Both use equal weight and the same dates as the portfolio.

**Comparison 1 (the main comparison):** all picks against all US common shares that meet these conditions:

- The listing is NYSE or Nasdaq.
- The market cap is $300M or more at the close before the quarter.
- The share has a close on at least one of the last 5 US trading days before the formation day.

The MonkScore of the company is not a condition. We do not include ETFs, funds, preferred shares, warrants, rights or units. A company that stops trading after the formation day stays in the benchmark.

**Comparison 2:** the picks that are S&P 500 members on the formation day (column `in_sp500`) against all S&P 500 members at the start of the formation day.

We make both benchmarks when the quarter ends, as they were on the formation day. We do not seal or publish the benchmark lists or their prices. For each benchmark, we publish the number of companies and the return.

## Methodology updates

We document material changes to our methodology and preserve previously published results.

[View methodology history →](CHANGELOG.md)

## Disclaimers

This is a model record. It measures the MonkScore signal with fixed rules.
It is not a fund. It is not a portfolio recommendation. It is not a personal trading record.
Some picks will lose money, and some companies will fail. Nothing here is investment advice or a solicitation.
MonkStreet is not a registered investment adviser. Speak to a licensed adviser before you invest.
Past performance does not show future results. Full disclaimer: [monk.st/disclaimer](https://www.monk.st/disclaimer).
