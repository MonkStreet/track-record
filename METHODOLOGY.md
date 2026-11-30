# Methodology

Version 1.3. In force from 30 November 2026. Version 1.2 was in force from 2 November 2026, version 1.1 from 26 October 2026, and version 1.0 from 1 October 2026; [CHANGELOG.md](CHANGELOG.md) lists what changed.
These rules govern every portfolio in this repository. They change only under section 9.
All times are New York time (America/New_York).

## 1. Selection

A company is in the portfolio if it meets all four conditions when we choose:

| Condition | Rule |
|---|---|
| Listing | NYSE or Nasdaq |
| Size | Market cap of $300M or more |
| Score | MonkScore of 90 or more |
| Trading | An adjusted close on at least one of the last 5 US trading days before the formation day |

MonkScore ranks each company against a peer group: companies in the same industry and region.
A score of 90 or more puts a company in about the top 10% of its own peer group.
So the share of US companies in the portfolio changes from quarter to quarter.

The input is the live score data on [app.monk.st](https://app.monk.st) when we choose.
There is no ranking, no limit on the number of names and no tie-break. The number of names changes from quarter to quarter.

A company is **eligible** if it meets the listing, size and trading conditions and has a MonkScore of any value. The portfolio is the eligible companies with a MonkScore of 90 or more. The eligible companies are also a benchmark (section 5).

## 2. Seal and reveal

We choose a portfolio on each formation day: 1 January, 1 April, 1 July and 1 October, after that day's scores publish.
We publish the seal before the 9:30 open of the first US trading day of the quarter.

| When | We publish |
|---|---|
| Formation day (seal) | `seals/YYYY-QN.seal`: one line with the SHA-256 fingerprint of `picks/YYYY-QN.csv`, the formation date, the number of names, and the model and methodology versions. From 2027-Q1, also the fingerprint of the S&P 500 member list and its page version number, and the fingerprint of the list of eligible companies (section 5) |
| | `seals/YYYY-QN.seal.ots`: an OpenTimestamps proof that the seal existed that day |
| | A GitHub release with the tag `YYYY-QN`. It attaches the `.seal` file and its `.ots` proof. |
| Next formation day (reveal) | `picks/YYYY-QN.csv`, byte for byte the sealed file. The release is marked as revealed. |

The pick file stays private until the reveal. Before we publish it, we check it against its seal.

We seal only if the portfolio has 150 to 600 names. Outside this band, we stop and find the cause.

If we miss the first day, we seal later, with the scores of that day. The portfolio then starts at the first 9:30 open after the fingerprint is public, not on the first trading day of the quarter. The results table marks it "sealed late".
We never skip a quarter. Entry (section 3) uses the actual release time.

### Pick file

The pick file has one row for each company, sorted by `ticker`.
The file holds scores and identifiers only: no prices, no market caps and no other financial values.

| Column | Contents |
|---|---|
| `ticker` | `EXCHANGE:SYMBOL` when we choose |
| `isin` | Durable identifier. Tickers get reused; ISINs do not. |
| `company_name` | Name when we choose |
| `sector` | Sector |
| `industry` | Industry |
| `monkscore` | MonkScore when we choose (90-100) |
| `model_version` | Model version in force (section 8) |
| `methodology_version` | Version of this document |
| `status` | `live`: chosen before entry |

## 3. Entry, holding period, exit

| Step | Rule |
|---|---|
| Entry | The official 9:30 open of the first US trading day of the quarter. This is the first open after the seal. |
| Hold | We add nothing, sell nothing early and do not rebalance. |
| Exit | The official 16:00 close of the last US trading day of the quarter. |

Only one portfolio is open at a time. The next portfolio enters at the next open, so the windows do not overlap.
The return from that last close to the next open is not in the record.

Example: a seal on Thursday 1 October 2026 enters at the 9:30 open of Thursday 1 October 2026.
It exits at the 16:00 close of Thursday 31 December 2026, the last trading day of the quarter.
1 January 2027 is a holiday. So the next portfolio enters at the 9:30 open of Monday 4 January 2027.

## 4. Returns

All prices are opens and closes in USD from a commercial market-data vendor, adjusted for splits and dividends. We do not deduct transaction costs.
We do not model spread or market impact.

We report each portfolio two ways: equal weight and by size. Both hold the same companies.

| Figure | Rule |
|---|---|
| Name return | Exit close / entry open - 1 |
| Portfolio return, equal weight | The mean of the name returns. Every company has the same weight at entry. |
| Portfolio return, by size | The mean of the name returns, each weighted by the company's market value at the close of the last US trading day before the quarter starts. No limit on any one weight. |
| Excess vs S&P 500, equal weight | Portfolio return (equal weight) - S&P 500 equal weight return |
| Excess vs S&P 500, by size | Portfolio return (by size) - S&P 500 return (by size) |
| Excess vs all eligible, equal weight | Portfolio return (equal weight) - all eligible companies' return (equal weight) |
| Excess vs all eligible, by size | Portfolio return (by size) - all eligible companies' return (by size) |
| Growth of $1 | The quarterly returns, compounded one quarter after the other. The same for each portfolio and each benchmark. |

A company's market value is its share price times its shares outstanding, in US dollars, from the same market-data vendor as the prices. We publish it in the column `market_value` of `results/YYYY-QN.csv`.

| Event during the hold | Treatment | `status` |
|---|---|---|
| None | Entry open to exit close | `held` |
| Split or cash dividend | Included in the adjusted prices | `held` |
| Other event, and the name still trades (for example a spin-off) | The vendor's adjusted series as it is | `held` |
| No price at the exit (merger, going private, delisting, a halt, or a gap in the vendor data) | Last available adjusted close, then cash at 0% until exit | `trading ceased` |
| No open on the entry day (a halt or a gap in the vendor data) | Cash at 0% until the first available adjusted open in the window, then held from that open | `late entry` |
| Confirmed bankruptcy, or delisting with no payout | Value of zero. The reason is in the results file. | `zero: <reason>` |
| Ticker change | Tracked through the ISIN. The pick file does not change. | `held` |

A gap in the vendor data is never valued at zero.

## 5. Benchmarks

We compare each way of weighting the portfolio with benchmarks weighted the same way. All benchmarks are built by us, with dividends, over the same window as the portfolio.

| Benchmark | Equal weight | By size | Compared with |
|---|---|---|---|
| S&P 500 | Every member gets the same weight | Every member is weighted by its market value at the close before the quarter starts, as the official index is | The portfolio, weighted the same way |
| All eligible companies | Every eligible company gets the same weight | Every eligible company is weighted by its market value at the close before the quarter starts | The portfolio, weighted the same way |

We measure "Excess" against each benchmark weighted the same way as the portfolio, so there are four figures: equal weight against the S&P 500 equal weight and against all eligible companies at equal weight, and by size against the S&P 500 by size and against all eligible companies by size. We never compare an equal-weight figure with a by-size figure.

Why two ways:

- Equal weight asks whether the picks did better than the average company.
- By size asks whether they did better than the market as most people hold it. In a size-weighted index, a few very large companies drive most of the result.
- Comparing an equal-weight portfolio with a size-weighted index, or the other way round, mostly measures how large companies did against small ones, not how the picks did.

Why the eligible companies:

- They are every company we could have picked: same listing, size and trading rules, with a MonkScore of any value.
- The comparison shows whether a score of 90 or more chose better than the pool it was chosen from.
- They include companies of every size from $300M, as the portfolio does. The S&P 500 holds only large companies.

Unlike the official indexes, we do not change the members or the weights during the quarter.
Each member gets the same price rules as a pick (section 4): the open of the entry day and the close of the exit day, adjusted for dividends.
An equal-weight benchmark return is the mean of the members' returns. A by-size benchmark return is their mean weighted by market value.
Market values follow the rule of section 4.

### S&P 500 members

The members are every company in the S&P 500 on the formation day.
We take them from the Wikipedia page "List of S&P 500 companies", as it stood at the start of the formation day (New York time).
We publish that list in `benchmarks/YYYY-QN.sp500.csv`, with the version number of the page. Anyone can open that version on Wikipedia and compare.
The list is by Wikipedia contributors, under the CC BY-SA 4.0 licence.

### Eligible companies

Every pick is in the list of eligible companies.
From 2027-Q1, we save the list when we choose, and the seal holds its SHA-256 fingerprint (section 2). So the list cannot change after we choose.
We do not publish the list. If we show it, anyone who sees it can check it against the fingerprint.
We publish the number of eligible companies and their returns, both ways.

## 6. Results

| File | When | Contents |
|---|---|---|
| `results/YYYY-QN.csv` | At close | One row for each pick: `ticker`, `isin`, `entry_date`, `entry_open`, `exit_date`, `exit_close`, `total_return`, `status`, `market_value` |
| `results/YYYY-QN.sp500ew.csv` | At close | One row for each S&P 500 member, with the same columns |
| `results/summary.csv` | At close, one new row | `portfolio`, `chosen`, `revealed`, `entry_date`, `exit_date`, `names`, `return`, `sp500ew_names`, `sp500ew_return`, `excess_vs_sp500ew`, `cumulative_growth_of_1`, `cumulative_sp500ew`, `sp500_return`, `cumulative_sp500`, `return_by_size`, `excess_by_size`, `cumulative_by_size`, `eligible_names`, `eligible_return`, `eligible_return_by_size`, `excess_vs_eligible`, `excess_vs_eligible_by_size`, `cumulative_eligible`, `cumulative_eligible_by_size` |
| `results/equity.svg` | At close, replaced | Growth of $1, one point for each closed quarter, in two panels: the portfolio equal weight with the equal-weight benchmarks, and the portfolio by size with the size-weighted benchmarks |

`return` and `excess_vs_sp500ew` keep their names: they are the equal-weight figures. `excess_by_size` is the by-size portfolio against the S&P 500.

We publish only quarterly portfolios. Each is sealed at the start of its quarter. Its list and its results are revealed together when the quarter ends. We publish no figures for a quarter that is still open.

At each reveal, we also publish a short note on the portfolio: `notes/YYYY-QN.md`.

`scripts/evaluate.py` makes every number in these files and in the README, from the committed files only, except the eligible companies' figures. We calculate those from the saved eligible list, with the rules of sections 4 and 5, and record them in `results/summary.csv`.
Apart from those, a number that it does not make is not official.

We report results. We make no statistical claims.

## 7. Integrity

- These files never change after commit: `picks/`, `benchmarks/`, `seals/*.seal`, `results/YYYY-QN.csv`, and `results/YYYY-QN.sp500ew.csv`.
- `results/summary.csv` only gets new rows.
- A `.seal.ots` proof changes once: we complete it when Bitcoin confirms it, a few hours after the seal.
- We correct errors in new commits and log them in [ERRATA.md](ERRATA.md): what was wrong, what changed, and why.
- An error in a closed portfolio gives a new results file. The old file stays.
- We never force-push or rebase.

## 8. Model versions

Each pick file shows the model version in force. [CHANGELOG.md](CHANGELOG.md) lists each model release.
A new model applies only to later portfolios. It never restates a published portfolio.

## 9. Rule changes

A rule change:

- gets a new methodology version, a stated reason and a [CHANGELOG.md](CHANGELOG.md) entry;
- applies only to portfolios chosen after it;
- is announced on X at least one calendar month before the first portfolio that it affects.

If a change alters the measurement, old and new portfolios are reported as separate series.

## 10. Disclaimers

This is a model record. It measures the MonkScore signal under fixed rules.
It is not a fund, not a portfolio recommendation and not a personal trading record.
Some picks will lose, and some will fail. Nothing here is investment advice or a solicitation.
MonkStreet is not a registered investment adviser. Speak to a licensed adviser before you invest.
Past performance does not indicate future results. Full disclaimer: [monk.st/disclaimer](https://www.monk.st/disclaimer).
