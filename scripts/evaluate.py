"""Make every number of the track record from the committed files.

    python scripts/evaluate.py                 check: recompute everything, compare with the files
    python scripts/evaluate.py --write         rewrite results/summary.csv, results/equity.svg and the README results
    python scripts/evaluate.py --close 2026-Q4 --prices <file.csv> --revealed 2027-01-04 --benchmarks <un>,<ur>,<sn>,<sr>
                                               write results/2026-Q4.csv, then --write

Inputs: picks/<Q>.csv, seals/<Q>.seal and results/<Q>.csv of each closed quarter (frozen at close).
Python standard library only. No network: the script never calls a price vendor.

EQUAL WEIGHT, TWO COMPARISONS (methodology 1.4). A return is the mean of the name returns.
  1. All picks against all US shares of $300M or more (every US common share on NYSE or Nasdaq of $300M or more at the
     close before the quarter that traded in the 5 US trading days before it, with or without a MonkScore).
  2. The picks that are S&P 500 members on the formation day (in_sp500 = 1 in results/<Q>.csv) against all members.
The pick figures of both comparisons are made here from results/<Q>.csv. The benchmark figures (the number of companies
and their return, for each benchmark) are made by us from public market information; this script cannot make them, so
--benchmarks gives them at close, they are written to results/summary.csv, and a check takes them from there. The script
checks their form only and makes every figure that follows from them (the excess, the growth of $1, the quarters won).

The prices file of --close has the columns group, ticker, isin, entry_date, entry_open, exit_date, exit_close, status,
in_sp500: one row per pick (group pick). The window (entry day, exit day) is the one shared by every held row.

A NAME THAT STOPS TRADING IN THE QUARTER (METHODOLOGY section 4):
  trading ceased   it stays in at its last close, then cash at 0% to the end of the quarter
  cash takeover    it was taken over for cash: exit_close is the cash price paid per share, exit_date its last trading day
  zero: <reason>   a confirmed bankruptcy or delisting with no payout: -100%
The return of each is exit_close / entry_open - 1.

A portfolio SEALED LATE (its formation-day seal was missed and a human sealed it later in the same
quarter) has a seal line ending in "sealed=late entry_date=<date>". Its entry is that day's open, the
first open after its GitHub release; its formation= is the day it was chosen. Its results must enter
on that day, the chain allows that later entry, and the README tables mark the row "sealed late".

Rounding: each return is rounded to 6 decimals when it is written. The chained values use the
written (rounded) returns, so anyone can check them from results/summary.csv alone.
"""

import argparse
import csv
import hashlib
import io
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GROUPS = ("pick",)
RESULT_COLUMNS = ["ticker", "isin", "entry_date", "entry_open", "exit_date", "exit_close", "total_return", "status", "in_sp500"]
PRICE_COLUMNS = ["group"] + [c for c in RESULT_COLUMNS if c != "total_return"]
BENCHMARK_COLUMNS = ["universe_names", "universe_return", "sp500_names", "sp500_return"]
SP500_NAMES = (480, 520)  # the S&P 500 has about 503 lines (some companies have two share classes)
SUMMARY_COLUMNS = ["portfolio", "chosen", "revealed", "entry_date", "exit_date",
                   "names", "return", "universe_names", "universe_return", "excess_vs_universe",
                   "sp500_picks", "sp500_picks_return", "sp500_names", "sp500_return", "excess_vs_sp500",
                   "cumulative_growth_of_1", "cumulative_universe", "cumulative_sp500_picks", "cumulative_sp500",
                   "quarters_won_vs_universe", "quarters_won_vs_sp500"]
STATUSES = ("held", "trading ceased", "late entry", "cash takeover")  # and "zero: <reason>"
CEASED = ("trading ceased", "cash takeover")
START, END = "<!-- results:start -->", "<!-- results:end -->"
UNIVERSE_LABEL = "all US shares of $300M or more"
SP500_LABEL = "the S&P 500 (equal weight)"


class EvaluationError(Exception):
    pass


def r6(x):
    return "%.6f" % round(x + 0.0, 6)


def quarter_shift(label, by):
    y, q = int(label[:4]), int(label[-1])
    i = y * 4 + q - 1 + by
    return "%d-Q%d" % (i // 4, i % 4 + 1)


def quarter_start_plus_week(day):
    return day[:8] + "07"


SEAL_LATE = re.compile(r" sealed=late entry_date=(\d{4}-\d{2}-\d{2})\n?$")


def formation_of(label):
    return "%s-%02d-01" % (label[:4], (int(label[-1]) - 1) * 3 + 1)


# ---- one portfolio --------------------------------------------------------------------------

def member_return(row, exit_date):
    """Total return of one row: adjusted exit close / adjusted entry open - 1. Applies the corporate-action statuses."""
    status = row["status"]
    if status.startswith("zero:"):
        if not status[5:].strip():
            raise EvaluationError("%s: a zero needs a reason (zero: <reason>)" % row["ticker"])
        return -1.0  # confirmed bankruptcy or delisting with no payout
    if status not in STATUSES:
        raise EvaluationError("%s: unknown status %r" % (row["ticker"], status))
    try:
        entry, exit_ = float(row["entry_open"]), float(row["exit_close"])
    except (TypeError, ValueError):
        raise EvaluationError("%s: missing entry open or exit close" % row["ticker"])
    if entry <= 0 or exit_ <= 0:
        raise EvaluationError("%s: a price is not positive" % row["ticker"])
    if status in ("held", "late entry") and row["exit_date"] != exit_date:
        raise EvaluationError("%s: exit date %s is not the portfolio exit %s" % (row["ticker"], row["exit_date"], exit_date))
    if status in CEASED and not (row["entry_date"] <= row["exit_date"] < exit_date):
        raise EvaluationError("%s: last trading day %s is not inside the window" % (row["ticker"], row["exit_date"]))
    if row["entry_date"] > row["exit_date"]:
        raise EvaluationError("%s: entry %s is after exit %s" % (row["ticker"], row["entry_date"], row["exit_date"]))
    # trading ceased: the last available close, then cash at 0% until exit. cash takeover: the cash paid, then cash at 0%.
    # late entry: cash at 0% until the first available open. All use the same formula.
    return exit_ / entry - 1.0


def from_series(ticker, isin, series, entry_date, exit_date, zero_reason=None):
    """One price row from a daily series {date: (adjusted open, adjusted close)}, by METHODOLOGY section 4.
    A gap in the data is never a zero: a zero needs a confirmed reason."""
    row = {"ticker": ticker, "isin": isin, "entry_date": "", "entry_open": "", "exit_date": "", "exit_close": ""}
    if zero_reason:
        row["status"] = "zero: " + zero_reason
        return row
    days = sorted(d for d in series if entry_date <= d <= exit_date)
    opens = [d for d in days if series[d][0] not in (None, "")]
    if not opens:
        raise EvaluationError("%s: no open in the window. Find the price, or give a confirmed zero reason." % ticker)
    entry = opens[0]
    closes = [d for d in days if d >= entry and series[d][1] not in (None, "")]
    last = closes[-1]
    row.update(entry_date=entry, entry_open=str(series[entry][0]), exit_date=last, exit_close=str(series[last][1]))
    row["status"] = "trading ceased" if last < exit_date else ("late entry" if entry > entry_date else "held")
    return row


def window_of(rows, what):
    """(entry_date, exit_date): the days shared by every held row. A held row on other days is an error."""
    days = set((r["entry_date"], r["exit_date"]) for r in rows if r["status"] == "held")
    if len(days) != 1:
        raise EvaluationError("%s: the held rows must share one entry day and one exit day, found %s"
                              % (what, ", ".join("%s..%s" % d for d in sorted(days)) or "none"))
    return days.pop()


def build_results(picks, prices):
    """picks: rows of picks/<Q>.csv. prices: PRICE_COLUMNS rows. Returns the frozen rows of results/<Q>.csv: one per
    pick, in pick-file order."""
    for p in prices:
        if p.get("group", "") not in GROUPS:
            raise EvaluationError("%s: unknown group %r (pick)" % (p.get("ticker"), p.get("group", "")))
    entry_date, exit_date = window_of(prices, "prices")
    by_isin = {}
    for p in prices:
        if p["isin"] in by_isin:
            raise EvaluationError("%s: two pick price rows" % p["isin"])
        by_isin[p["isin"]] = p
    want = [x["isin"] for x in picks]
    missing = [w for w in want if w not in by_isin]
    if missing:
        raise EvaluationError("no pick price row for: %s" % ", ".join(missing[:10]))
    extra = sorted(set(by_isin) - set(want))
    if extra:
        raise EvaluationError("pick price rows for names not in the list: %s" % ", ".join(extra[:10]))

    def frozen(p):
        ret = member_return(p, exit_date)  # checks the status first
        late = p["status"] in ("late entry",) + CEASED and p["entry_date"] > entry_date
        if not p["status"].startswith("zero:") and p["entry_date"] != entry_date and not late:
            raise EvaluationError("%s: entry date %s is not the portfolio entry %s" % (p["ticker"], p["entry_date"], entry_date))
        if p.get("in_sp500") not in ("0", "1"):
            raise EvaluationError("%s: in_sp500 must be 1 or 0" % p["ticker"])
        row = {c: p.get(c, "") for c in RESULT_COLUMNS}
        row["total_return"] = r6(ret)
        return row

    return [frozen(by_isin[w]) for w in want]


def mean_return(rows, label, what, exit_date):
    if not rows:
        raise EvaluationError("%s: no %s rows" % (label, what))
    for r in rows:  # the committed returns must follow from the committed closes
        if r["total_return"] != r6(member_return(r, exit_date)):
            raise EvaluationError("%s %s %s: total_return does not follow from its closes" % (label, what, r["ticker"]))
    return sum(float(r["total_return"]) for r in rows) / len(rows)


def benchmark_figures(label, bench, names):
    """The benchmark figures given at close or committed in results/summary.csv, checked for form only."""
    if not bench or any(bench.get(c, "") == "" for c in BENCHMARK_COLUMNS):
        raise EvaluationError("%s: no benchmark figures (--benchmarks <universe names>,<universe return>,<S&P 500 names>,<S&P 500 return>)" % label)
    out = {}
    for c in ("universe_names", "sp500_names"):
        if not re.match(r"^[1-9]\d*$", bench[c]):
            raise EvaluationError("%s: %s is not a whole number" % (label, c))
        out[c] = bench[c]
    if int(out["universe_names"]) < names:
        raise EvaluationError("%s: %s companies of $300M or more, fewer than the %d picks" % (label, out["universe_names"], names))
    if not SP500_NAMES[0] <= int(out["sp500_names"]) <= SP500_NAMES[1]:
        raise EvaluationError("%s: %s S&P 500 members, not %d to %d" % (label, out["sp500_names"], SP500_NAMES[0], SP500_NAMES[1]))
    for c in ("universe_return", "sp500_return"):
        try:
            v = float(bench[c])
        except (TypeError, ValueError):
            raise EvaluationError("%s: %s is not a number" % (label, c))
        if not (math.isfinite(v) and v > -1.0):
            raise EvaluationError("%s: %s is not a return above -100%%" % (label, c))
        out[c] = r6(v)
    return out


def summarize(label, results, chosen, revealed, bench):
    """One summary row without the chained columns. results: results/<Q>.csv rows; bench: the benchmark figures."""
    entry_date, exit_date = window_of(results, label)
    ret = r6(mean_return(results, label, "pick", exit_date))
    inside = [r for r in results if r["in_sp500"] == "1"]
    if not inside:
        raise EvaluationError("%s: no pick is an S&P 500 member; comparison 2 has no portfolio. A human must decide." % label)
    spp = r6(mean_return(inside, label, "pick", exit_date))
    b = benchmark_figures(label, bench, len(results))
    return {"portfolio": label, "chosen": chosen, "revealed": revealed, "entry_date": entry_date, "exit_date": exit_date,
            "names": str(len(results)), "return": ret, "universe_names": b["universe_names"], "universe_return": b["universe_return"],
            "excess_vs_universe": r6(float(ret) - float(b["universe_return"])),
            "sp500_picks": str(len(inside)), "sp500_picks_return": spp, "sp500_names": b["sp500_names"], "sp500_return": b["sp500_return"],
            "excess_vs_sp500": r6(float(spp) - float(b["sp500_return"]))}


def chain(rows, late=None):
    """Add the cumulative columns: the growth of $1 of each side, and the quarters won (excess above 0) of each comparison.
    Portfolios do not overlap, so values compound quarter after quarter. Each portfolio exits at the last close of its
    quarter and the next one enters at the first open of the next quarter: after the previous exit, and within a week of
    the formation day. late: {portfolio: entry_date} of the portfolios sealed late. Such a portfolio enters on its sealed
    entry day, which may be any day of its quarter (cash at 0% from the formation day until then)."""
    late = late or {}
    rows = sorted(rows, key=lambda r: r["portfolio"])
    g = {"cumulative_growth_of_1": 1.0, "cumulative_universe": 1.0, "cumulative_sp500_picks": 1.0, "cumulative_sp500": 1.0}
    src = {"cumulative_growth_of_1": "return", "cumulative_universe": "universe_return",
           "cumulative_sp500_picks": "sp500_picks_return", "cumulative_sp500": "sp500_return"}
    won_u = won_s = 0
    prev = None
    for r in rows:
        if prev is not None:
            if r["portfolio"] != quarter_shift(prev["portfolio"], 1):
                raise EvaluationError("%s does not follow %s: a quarter is missing" % (r["portfolio"], prev["portfolio"]))
            f = formation_of(r["portfolio"])
            if r["portfolio"] in late:  # sealed late: any day of its own quarter
                ok = prev["exit_date"] < f <= r["entry_date"] < formation_of(quarter_shift(r["portfolio"], 1))
            else:
                ok = prev["exit_date"] < f <= r["entry_date"] <= quarter_start_plus_week(f)
            if not ok:
                raise EvaluationError("%s enters on %s, but %s exits on %s: the chain has a gap or an overlap"
                                      % (r["portfolio"], r["entry_date"], prev["portfolio"], prev["exit_date"]))
        for k in g:
            g[k] = float(r6(g[k] * (1 + float(r[src[k]]))))
            r[k] = r6(g[k])
        won_u += float(r["excess_vs_universe"]) > 0
        won_s += float(r["excess_vs_sp500"]) > 0
        r["quarters_won_vs_universe"], r["quarters_won_vs_sp500"] = str(won_u), str(won_s)
        prev = r
    return rows


# ---- files ----------------------------------------------------------------------------------

def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def to_csv(rows, columns):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in columns})
    return buf.getvalue()


def seal_labels(root):
    d = os.path.join(root, "seals")
    return [m.group(1) for m in (re.match(r"^(\d{4}-Q[1-4])\.seal$", f) for f in (sorted(os.listdir(d)) if os.path.isdir(d) else [])) if m]


def seal_fields(root, label):
    """The key=value fields of a seal line."""
    return dict(re.findall(r"(\w+)=(\S+)", read_text(os.path.join(root, "seals", label + ".seal"))))


def check_against_seal(root, label, names):
    """The revealed list is the sealed list: the SHA-256 of the bytes of picks/<Q>.csv equals sha256= of seals/<Q>.seal, the seal
    names that file, and names= equals the number of picks. Otherwise every figure would be about another list."""
    path = os.path.join(root, "seals", label + ".seal")
    if not os.path.exists(path):
        raise EvaluationError("%s: no seal (seals/%s.seal)" % (label, label))
    seal = seal_fields(root, label)
    with open(os.path.join(root, "picks", label + ".csv"), "rb") as f:
        got = hashlib.sha256(f.read()).hexdigest()
    if seal.get("sha256") != got:
        raise EvaluationError("%s: picks/%s.csv has SHA-256 %s, but its seal says %s. It is not the sealed list."
                              % (label, label, got, seal.get("sha256")))
    if seal.get("file") != "picks/%s.csv" % label:
        raise EvaluationError("%s: the seal names the file %s, not picks/%s.csv" % (label, seal.get("file"), label))
    if seal.get("names") != str(names):
        raise EvaluationError("%s: the seal says names=%s, but picks/%s.csv has %d" % (label, seal.get("names"), label, names))


def seals(root):
    return {label: seal_fields(root, label)["formation"] for label in seal_labels(root)}


def late_entries(root):
    """{portfolio: entry_date} of the portfolios sealed late, from their seal lines."""
    out = {}
    d = os.path.join(root, "seals")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        m = re.match(r"^(\d{4}-Q[1-4])\.seal$", f)
        if m:
            text = read_text(os.path.join(d, f))
            if "sealed=late" in text or "entry_date=" in text:
                x = SEAL_LATE.search(text)
                if not x:
                    raise EvaluationError("%s: a late seal needs \"sealed=late entry_date=<date>\" at the end of its line" % m.group(1))
                out[m.group(1)] = x.group(1)
    return out


def chosen_cell(chosen, label, late):
    return "%s, sealed late (entry %s)" % (chosen, late[label]) if label in late else chosen


def fingerprint_cell(root, label):
    """First 8 characters of the seal's SHA-256, linked to the seal file."""
    path = os.path.join(root, "seals", label + ".seal")
    if not os.path.exists(path):
        return "-"
    m = re.search(r"sha256=([0-9a-f]{64})", read_text(path))
    if not m:
        raise EvaluationError("%s: seal has no sha256" % label)
    return "[`%s`](seals/%s.seal)" % (m.group(1)[:8], label)


def closed_labels(root):
    d = os.path.join(root, "results")
    return sorted(f[:-4] for f in (os.listdir(d) if os.path.isdir(d) else []) if re.match(r"^\d{4}-Q[1-4]\.csv$", f))


def compute_summary(root, revealed, bench=None):
    """revealed: {label: date}; bench: {label: the benchmark figures}, from the committed summary or given by --close."""
    bench = bench or {}
    chosen = seals(root)
    late = late_entries(root)
    rows = []
    for label in closed_labels(root):
        if label not in revealed:
            raise EvaluationError("%s: no reveal date" % label)
        picks = read_csv(os.path.join(root, "picks", label + ".csv"))
        check_against_seal(root, label, len(picks))
        results = read_csv(os.path.join(root, "results", label + ".csv"))
        if [r["isin"] for r in results] != [p["isin"] for p in picks]:
            raise EvaluationError("%s: results/%s.csv does not list the picks of picks/%s.csv" % (label, label, label))
        row = summarize(label, results, chosen.get(label, ""), revealed[label], bench.get(label))
        if label in late and row["entry_date"] != late[label]:
            raise EvaluationError("%s was sealed late with entry %s, but its results enter on %s" % (label, late[label], row["entry_date"]))
        rows.append(row)
    return chain(rows, late)


def pct(x):
    return "%+.2f%%" % (float(x) * 100)


TABLES = (("All picks against %s" % UNIVERSE_LABEL, ("names", "return", "universe_names", "universe_return", "excess_vs_universe")),
          ("Picks in the S&P 500 against %s" % SP500_LABEL, ("sp500_picks", "sp500_picks_return", "sp500_names", "sp500_return", "excess_vs_sp500")))


def results_block(summary, root):
    """Two tables, one for each comparison (METHODOLOGY section 5), then the since-launch lines."""
    late = late_entries(root)
    closed = set(r["portfolio"] for r in summary)
    out = []
    for title, cols in TABLES:
        out += ["**%s**" % title, "",
                "| Portfolio | Chosen | Fingerprint | Revealed | Picks | Return | Benchmark companies | Benchmark return | Excess | Note |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        lines = []
        for r in summary:
            note = "notes/%s.md" % r["portfolio"]
            figures = [r[cols[0]], pct(r[cols[1]]), r[cols[2]], pct(r[cols[3]]), pct(r[cols[4]])]
            lines.append("| [%s](results/%s.csv) | %s | %s | %s | %s | %s |" % (
                r["portfolio"], r["portfolio"], chosen_cell(r["chosen"], r["portfolio"], late), fingerprint_cell(root, r["portfolio"]), r["revealed"],
                " | ".join(figures), "[note](%s)" % note if os.path.exists(os.path.join(root, note)) else "-"))
        for label, chosen in sorted(seals(root).items()):
            if label in closed:
                continue  # an open quarter shows no figures (METHODOLOGY section 6)
            lines.append("| %s | %s | %s | due %s | - | - | - | - | - | - |" % (label, chosen_cell(chosen, label, late), fingerprint_cell(root, label), formation_of(quarter_shift(label, 1))))
        # Newest first: the open quarter, then the latest closed one. Rows sort by portfolio label.
        out += sorted(lines, key=lambda l: l.split("|")[1].strip().strip("[").split("]")[0], reverse=True) + [""]
    if summary:
        last, n = summary[-1], len(summary)
        out.append("Since launch, all picks: $1 is now $%.2f. In %s: $%.2f. Quarters won: %s of %d." % (
            float(last["cumulative_growth_of_1"]), UNIVERSE_LABEL, float(last["cumulative_universe"]), last["quarters_won_vs_universe"], n))
        out.append("")
        out.append("Since launch, picks in the S&P 500: $1 is now $%.2f. In %s: $%.2f. Quarters won: %s of %d." % (
            float(last["cumulative_sp500_picks"]), SP500_LABEL, float(last["cumulative_sp500"]), last["quarters_won_vs_sp500"], n))
        out.append("")
        out.append("![Growth of $1 for each comparison, at equal weight, one point for each closed quarter](results/equity.svg)")
    else:
        out.append("Since launch: no portfolio has closed yet.")
    return "\n".join(out)


# ---- the equity curve -----------------------------------------------------------------------

SVG_W, SVG_H = 720, 360
SVG_LEFT, SVG_RIGHT, SVG_TOP, SVG_BOTTOM = 72, 64, 56, 56
RECORD_COLOR, BENCH_COLOR = "#2a78d6", "#eb6834"
DASH = ' stroke-dasharray="6 4"'


def nice_step(span):
    for step in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0):
        if span / step <= 6:
            return step
    return 20.0


def equity_svg(summary):
    """Growth of $1 in two panels on one scale, one for each comparison: all picks and all US shares of $300M or more;
    the picks in the S&P 500 and the S&P 500 (equal weight). One point per closed quarter, from 1.00.
    Plain SVG: no script, no external font. The same summary always gives the same bytes."""
    labels = ["Start"] + [r["portfolio"] for r in summary]

    def col(k):
        return [1.0] + [float(r[k]) for r in summary]

    panels = (("All picks against all US shares of $300M or more",
               ((col("cumulative_growth_of_1"), RECORD_COLOR, "", "All picks"),
                (col("cumulative_universe"), BENCH_COLOR, DASH, "All US shares of $300M or more"))),
              ("Picks in the S&amp;P 500 against the S&amp;P 500 (equal weight)",
               ((col("cumulative_sp500_picks"), RECORD_COLOR, "", "Picks in the S&amp;P 500"),
                (col("cumulative_sp500"), BENCH_COLOR, DASH, "S&amp;P 500 (equal weight)"))))
    every = [v for _, lines in panels for values, _, _, _ in lines for v in values]
    step = nice_step(max(every) - min(every) or 0.1)
    lo = math.floor(min(every) / step + 1e-9) * step
    hi = math.ceil(max(every) / step - 1e-9) * step
    if hi - lo < step:
        lo, hi = lo - step, hi + step
    pw, ph = SVG_W - SVG_LEFT - SVG_RIGHT, SVG_H - SVG_TOP - SVG_BOTTOM
    n = len(labels)

    def x(i):
        return SVG_LEFT + (pw * i / (n - 1) if n > 1 else pw / 2)

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
           'font-family="sans-serif" font-size="12" role="img" aria-labelledby="t">' % (SVG_W, 2 * SVG_H, SVG_W, 2 * SVG_H),
           '<title id="t">Growth of $1 by closed quarter, at equal weight. All picks against all US shares of $300M or more; '
           'picks in the S&amp;P 500 against the S&amp;P 500</title>',
           '<rect width="%d" height="%d" fill="#fcfcfb"/>' % (SVG_W, 2 * SVG_H)]
    ticks = int(round((hi - lo) / step))
    for p, (title, lines) in enumerate(panels):
        oy = p * SVG_H

        def y(v, oy=oy):
            return oy + SVG_TOP + ph * (hi - v) / (hi - lo)

        out.append('<text x="%d" y="%d" fill="#0b0b0b" font-weight="bold" font-size="14">%s</text>' % (SVG_LEFT, oy + 20, title))
        for k in range(ticks + 1):
            v = lo + k * step
            out.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s" stroke-width="1"/>'
                       % (SVG_LEFT, y(v), SVG_LEFT + pw, y(v), "#52514e" if abs(v - 1.0) < 1e-9 else "#e4e3df"))
            out.append('<text x="%d" y="%.1f" text-anchor="end" fill="#52514e">$%.2f</text>' % (SVG_LEFT - 8, y(v) + 4, v))
        for i, label in enumerate(labels):
            out.append('<text x="%.1f" y="%d" text-anchor="middle" fill="#52514e">%s</text>' % (x(i), oy + SVG_TOP + ph + 20, label))
        out.append('<text x="%.1f" y="%d" text-anchor="middle" fill="#0b0b0b">End of quarter</text>'
                   % (SVG_LEFT + pw / 2, oy + SVG_H - 12))
        out.append('<text x="16" y="%.1f" text-anchor="middle" fill="#0b0b0b" transform="rotate(-90 16 %.1f)">Growth of $1</text>'
                   % (oy + SVG_TOP + ph / 2, oy + SVG_TOP + ph / 2))
        for values, color, dash, _ in reversed(lines):  # the picks last, on top
            pts = " ".join("%.1f,%.1f" % (x(i), y(v)) for i, v in enumerate(values))
            out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2"%s/>' % (pts, color, dash))
            for i, v in enumerate(values):
                out.append('<circle cx="%.1f" cy="%.1f" r="4" fill="%s" stroke="#fcfcfb" stroke-width="2"/>' % (x(i), y(v), color))
            out.append('<text x="%.1f" y="%.1f" fill="#0b0b0b">$%.2f</text>' % (x(n - 1) + 10, y(values[-1]) + 4, values[-1]))
        for k, (_, color, dash, name) in enumerate(lines):
            lx, ly = SVG_LEFT + k * 280, oy + 40
            out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="2"%s/>' % (lx, ly, lx + 24, ly, color, dash))
            out.append('<text x="%d" y="%d" fill="#0b0b0b">%s</text>' % (lx + 30, ly + 4, name))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def readme_with(root, block):
    text = read_text(os.path.join(root, "README.md"))
    a, b = text.find(START), text.find(END)
    if a < 0 or b < a:
        raise EvaluationError("README.md has no results markers")
    return text[:a + len(START)] + "\n" + block + "\n" + text[b:]


def committed_revealed(root):
    p = os.path.join(root, "results", "summary.csv")
    return ({r["portfolio"]: r["revealed"] for r in read_csv(p)}, read_csv(p)) if os.path.exists(p) else ({}, [])


def committed_benchmarks(old):
    """The benchmark figures of the committed summary: this script cannot make them (METHODOLOGY section 5)."""
    return {r["portfolio"]: {c: r.get(c, "") for c in BENCHMARK_COLUMNS} for r in old}


def parse_benchmarks(text):
    parts = (text or "").split(",")
    if len(parts) != len(BENCHMARK_COLUMNS):
        raise EvaluationError("--benchmarks needs <universe names>,<universe return>,<S&P 500 names>,<S&P 500 return>")
    return dict(zip(BENCHMARK_COLUMNS, (s.strip() for s in parts)))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make every number of the track record from the committed files.")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--close")
    ap.add_argument("--prices")
    ap.add_argument("--revealed")
    ap.add_argument("--benchmarks")
    ap.add_argument("--root", default=ROOT)
    a = ap.parse_args(argv)
    root = a.root
    revealed, old = committed_revealed(root)
    bench = committed_benchmarks(old)
    try:
        if a.close:
            if not (a.prices and a.revealed and a.benchmarks):
                raise EvaluationError("--close needs --prices, --revealed and --benchmarks")
            bench[a.close] = parse_benchmarks(a.benchmarks)
            out = os.path.join(root, "results", a.close + ".csv")
            if os.path.exists(out):
                raise EvaluationError("results/%s exists. A closed report never changes." % os.path.basename(out))
            picks = read_csv(os.path.join(root, "picks", a.close + ".csv"))
            check_against_seal(root, a.close, len(picks))
            built = build_results(picks, read_csv(a.prices))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "w", newline="", encoding="utf-8") as f:
                f.write(to_csv(built, RESULT_COLUMNS))
            revealed[a.close] = a.revealed
            a.write = True
        summary = compute_summary(root, revealed, bench)
        for o, n in zip(old, summary):  # summary.csv is append-only
            if any(o.get(c) != n[c] for c in SUMMARY_COLUMNS):
                raise EvaluationError("results/summary.csv row %s would change. It is append-only." % o["portfolio"])
        summary_text = to_csv(summary, SUMMARY_COLUMNS)
        readme = readme_with(root, results_block(summary, root))
        svg_path = os.path.join(root, "results", "equity.svg")
        svg = equity_svg(summary) if summary else None
        if a.write:
            if summary:
                with open(os.path.join(root, "results", "summary.csv"), "w", newline="", encoding="utf-8") as f:
                    f.write(summary_text)
                with open(svg_path, "w", newline="", encoding="utf-8") as f:
                    f.write(svg)
            with open(os.path.join(root, "README.md"), "w", newline="", encoding="utf-8") as f:
                f.write(readme)
            print("evaluate.py: wrote %d closed portfolio(s)." % len(summary))
            return 0
        bad = []
        sp = os.path.join(root, "results", "summary.csv")
        if (read_text(sp) if os.path.exists(sp) else (summary_text if not summary else "")) != summary_text:
            bad.append("results/summary.csv")
        if svg is not None and (read_text(svg_path) if os.path.exists(svg_path) else None) != svg:
            bad.append("results/equity.svg")
        if read_text(os.path.join(root, "README.md")) != readme:
            bad.append("README.md results")
        if bad:
            print("evaluate.py: MISMATCH in " + ", ".join(bad))
            return 1
        print("evaluate.py: OK. %d closed portfolio(s); every number matches the committed files." % len(summary))
        return 0
    except EvaluationError as e:
        print("evaluate.py: " + str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
