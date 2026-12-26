"""Tests for evaluate.py on a planted example. Run: python scripts/test_evaluate.py"""

import hashlib
import os
import shutil
import tempfile
import unittest

import evaluate as E

PICKS = [{"ticker": "NYSE:AAA", "isin": "US0000000001"}, {"ticker": "NASDAQ:BBB", "isin": "US0000000002"},
         {"ticker": "NYSE:CCC", "isin": "US0000000003"}, {"ticker": "NYSE:DDD", "isin": "US0000000004"}]
BENCH = {"universe_names": "3500", "universe_return": "0.010000", "sp500_names": "503", "sp500_return": "0.020000"}
BENCH_ARG = "3500,0.01,503,0.02"


def price(ticker, isin, entry, exit_, status="held", entry_date="2026-10-01", exit_date="2026-12-31", in_sp500="0"):
    return {"group": "pick", "ticker": ticker, "isin": isin, "entry_date": entry_date, "entry_open": entry,
            "exit_date": exit_date, "exit_close": exit_, "status": status, "in_sp500": in_sp500}


def prices(entry="2026-10-01"):
    return [price("NYSE:AAA", "US0000000001", "100", "110", entry_date=entry, in_sp500="1"),                     # +10%, in the S&P 500
            price("NASDAQ:BBB", "US0000000002", "50", "45", entry_date=entry, in_sp500="1"),                     # -10%, in the S&P 500
            price("NYSE:CCC", "US0000000003", "40", "50", "cash takeover", entry, "2026-11-16"),                 # +25%, taken over for cash
            price("NYSE:DDD", "US0000000004", "", "", "zero: bankruptcy, no payout", "", "")]                    # -100%


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path


PICKS_TEXT = "ticker,isin\n" + "".join("%s,%s\n" % (p["ticker"], p["isin"]) for p in PICKS)
SHA = hashlib.sha256(PICKS_TEXT.encode("utf-8")).hexdigest()  # the planted seal is the seal of the planted list
FP = SHA[:8]
ON_TIME = "sha256=%s file=picks/2026-Q4.csv formation=2026-10-01 names=4 model=3.9.17 methodology=1.0\n" % SHA
LATE = "sha256=%s file=picks/2026-Q4.csv formation=2026-10-07 names=4 model=3.9.17 methodology=1.0 sealed=late entry_date=2026-10-08\n" % SHA


def plant_repo(root, seal):
    write(root, "picks/2026-Q4.csv", PICKS_TEXT)
    write(root, "seals/2026-Q4.seal", seal)
    write(root, "README.md", "x\n%s\n%s\n" % (E.START, E.END))


class OnePortfolio(unittest.TestCase):
    def test_green_returns(self):
        rows = E.build_results(PICKS, prices())
        self.assertEqual([r["total_return"] for r in rows], ["0.100000", "-0.100000", "0.250000", "-1.000000"])
        self.assertEqual([r["in_sp500"] for r in rows], ["1", "1", "0", "0"])

    def test_green_the_two_comparisons(self):
        s = E.summarize("2026-Q4", E.build_results(PICKS, prices()), "2026-10-01", "2027-01-04", BENCH)
        self.assertEqual((s["names"], s["return"], s["universe_names"], s["universe_return"], s["excess_vs_universe"]),
                         ("4", "-0.187500", "3500", "0.010000", "-0.197500"))
        self.assertEqual((s["sp500_picks"], s["sp500_picks_return"], s["sp500_names"], s["sp500_return"], s["excess_vs_sp500"]),
                         ("2", "0.000000", "503", "0.020000", "-0.020000"))

    def test_green_the_columns(self):
        self.assertEqual([c for c in E.SUMMARY_COLUMNS if c.startswith("excess")], ["excess_vs_universe", "excess_vs_sp500"])
        self.assertEqual(E.GROUPS, ("pick",))
        self.assertFalse([c for c in E.SUMMARY_COLUMNS + E.RESULT_COLUMNS if "eligible" in c or "size" in c or c == "market_value"])

    def test_red_benchmark_figures_missing_or_malformed(self):
        rows = E.build_results(PICKS, prices())
        for bad, why in ((None, "no benchmark figures"), (dict(BENCH, universe_names="3"), "fewer than the 4 picks"),
                         (dict(BENCH, universe_names="35.5"), "not a whole number"), (dict(BENCH, sp500_names="400"), "not 480 to 520"),
                         (dict(BENCH, universe_return="n/a"), "universe_return is not a number"),
                         (dict(BENCH, sp500_return="-1"), "not a return above -100%")):
            with self.assertRaisesRegex(E.EvaluationError, why):
                E.summarize("2026-Q4", rows, "2026-10-01", "2027-01-04", bad)

    def test_red_the_benchmarks_argument(self):
        with self.assertRaisesRegex(E.EvaluationError, "--benchmarks needs"):
            E.parse_benchmarks("3500,0.01")

    def test_red_no_pick_in_the_sp500(self):
        rows = [dict(r, in_sp500="0") for r in E.build_results(PICKS, prices())]
        with self.assertRaisesRegex(E.EvaluationError, "no pick is an S&P 500 member"):
            E.summarize("2026-Q4", rows, "2026-10-01", "2027-01-04", BENCH)

    def test_red_a_bad_in_sp500(self):
        p = prices()
        p[0]["in_sp500"] = "yes"
        with self.assertRaisesRegex(E.EvaluationError, "in_sp500 must be 1 or 0"):
            E.build_results(PICKS, p)

    def test_green_a_cash_takeover_is_valued_at_the_cash_price(self):
        ccc = E.build_results(PICKS, prices())[2]
        self.assertEqual((ccc["status"], ccc["exit_date"], ccc["total_return"]), ("cash takeover", "2026-11-16", "0.250000"))

    def test_red_a_cash_takeover_on_the_last_day(self):
        p = prices()
        p[2]["exit_date"] = "2026-12-31"
        with self.assertRaisesRegex(E.EvaluationError, "not inside the window"):
            E.build_results(PICKS, p)

    def test_red_a_zero_without_a_reason(self):
        p = prices()
        p[3]["status"] = "zero: "
        with self.assertRaisesRegex(E.EvaluationError, "needs a reason"):
            E.build_results(PICKS, p)

    def test_red_an_unknown_group(self):
        p = prices()
        p[1]["group"] = "universe"
        with self.assertRaisesRegex(E.EvaluationError, "unknown group"):
            E.build_results(PICKS, p)

    def test_red_the_old_no_price_status_is_refused(self):
        p = prices()
        p[3]["status"] = "no price"
        with self.assertRaisesRegex(E.EvaluationError, "unknown status"):
            E.build_results(PICKS, p)

    def test_red_missing_exit_price(self):
        p = prices()
        p[0]["exit_close"] = ""
        with self.assertRaisesRegex(E.EvaluationError, "missing entry open or exit close"):
            E.build_results(PICKS, p)

    def test_red_held_rows_on_different_days(self):
        p = prices()
        p[1]["exit_date"] = "2026-12-01"
        with self.assertRaisesRegex(E.EvaluationError, "share one entry day and one exit day"):
            E.build_results(PICKS, p)

    def test_red_a_late_entry_that_exits_early(self):
        p = prices()
        p[1].update(status="late entry", entry_date="2026-10-02", exit_date="2026-12-01")
        with self.assertRaisesRegex(E.EvaluationError, "not the portfolio exit"):
            E.build_results(PICKS, p)

    def test_red_a_pick_without_a_price_row(self):
        with self.assertRaisesRegex(E.EvaluationError, "no pick price row"):
            E.build_results(PICKS, prices()[1:])

    def test_red_a_price_row_for_a_name_not_in_the_list(self):
        with self.assertRaisesRegex(E.EvaluationError, "not in the list: US0000000099"):
            E.build_results(PICKS, prices() + [price("NYSE:XTRA", "US0000000099", "100", "102")])

    def test_red_a_return_that_does_not_follow_from_its_closes(self):
        rows = E.build_results(PICKS, prices())
        rows[0]["total_return"] = "0.200000"
        with self.assertRaisesRegex(E.EvaluationError, "does not follow"):
            E.summarize("2026-Q4", rows, "2026-10-01", "2027-01-04", BENCH)


SERIES = {"2026-10-01": ("100", "101"), "2026-10-02": ("101", "102"), "2026-11-02": ("103", "104"),
          "2026-12-30": ("108", "109"), "2026-12-31": ("109", "110")}


class FromSeries(unittest.TestCase):
    def test_green_a_full_series_is_held(self):
        r = E.from_series("NYSE:AAA", "US1", SERIES, "2026-10-01", "2026-12-31")
        self.assertEqual((r["status"], r["entry_open"], r["exit_close"]), ("held", "100", "110"))

    def test_red_a_mid_quarter_gap_is_valued_at_the_last_close_not_zero(self):
        s = {d: v for d, v in SERIES.items() if d < "2026-11-03"}
        r = E.from_series("NYSE:AAA", "US1", s, "2026-10-01", "2026-12-31")
        self.assertEqual((r["status"], r["exit_date"], r["exit_close"]), ("trading ceased", "2026-11-02", "104"))

    def test_red_no_price_in_the_window_is_not_a_silent_zero(self):
        with self.assertRaisesRegex(E.EvaluationError, "confirmed zero reason"):
            E.from_series("NYSE:AAA", "US1", {}, "2026-10-01", "2026-12-31")


def summary_row(label, entry, exit_, ret, u, spp=None, sp=None):
    spp = ret if spp is None else spp
    sp = u if sp is None else sp
    return {"portfolio": label, "entry_date": entry, "exit_date": exit_, "return": ret, "universe_return": u,
            "excess_vs_universe": E.r6(float(ret) - float(u)), "sp500_picks_return": spp, "sp500_return": sp,
            "excess_vs_sp500": E.r6(float(spp) - float(sp))}


class Chain(unittest.TestCase):
    def test_green_chaining_and_quarters_won(self):
        rows = E.chain([summary_row("2026-Q4", "2026-10-01", "2026-12-31", "0.100000", "0.020000", "0.050000", "0.060000"),
                        summary_row("2027-Q1", "2027-01-04", "2027-03-31", "-0.050000", "0.010000", "0.030000", "0.010000")])
        self.assertEqual([(r["cumulative_growth_of_1"], r["cumulative_universe"], r["cumulative_sp500_picks"], r["cumulative_sp500"]) for r in rows],
                         [("1.100000", "1.020000", "1.050000", "1.060000"), ("1.045000", "1.030200", "1.081500", "1.070600")])
        self.assertEqual([(r["quarters_won_vs_universe"], r["quarters_won_vs_sp500"]) for r in rows], [("1", "0"), ("1", "1")])

    def test_red_a_gap_an_overlap_or_a_missing_quarter(self):
        for second, why in ((summary_row("2027-Q1", "2027-01-11", "2027-03-31", "0.1", "0"), "gap or an overlap"),
                            (summary_row("2027-Q2", "2027-04-01", "2027-06-30", "0.1", "0"), "quarter is missing")):
            with self.assertRaisesRegex(E.EvaluationError, why):
                E.chain([summary_row("2026-Q4", "2026-10-01", "2026-12-31", "0.1", "0"), second])

    def test_red_a_list_that_is_not_the_sealed_list(self):
        # A list that is not the sealed list (a changed byte, a wrong names=, a seal of another file) is refused at close
        # and at every later check.
        for picks_text, seal in ((PICKS_TEXT.replace("NYSE:DDD", "NYSE:DDE"), ON_TIME),                 # a changed list
                                 (PICKS_TEXT.replace("\n", "\r\n"), ON_TIME),                          # the same list saved again with CRLF
                                 (PICKS_TEXT, ON_TIME.replace("names=4", "names=5")),                    # the seal counts another list
                                 (PICKS_TEXT, ON_TIME.replace("file=picks/2026-Q4.csv", "file=picks/x.csv"))):
            root = tempfile.mkdtemp()
            try:
                plant_repo(root, seal)
                write(root, "picks/2026-Q4.csv", picks_text)
                p = write(root, "prices.csv", E.to_csv(prices(), E.PRICE_COLUMNS))
                self.assertEqual(E.main(["--root", root, "--close", "2026-Q4", "--prices", p, "--revealed", "2027-01-04", "--benchmarks", BENCH_ARG]), 1)
                self.assertFalse(os.path.exists(os.path.join(root, "results", "2026-Q4.csv")))
            finally:
                shutil.rmtree(root)
        # and a list swapped after a clean close is caught by the plain check
        root = tempfile.mkdtemp()
        try:
            plant_repo(root, ON_TIME)
            p = write(root, "prices.csv", E.to_csv(prices(), E.PRICE_COLUMNS))
            self.assertEqual(E.main(["--root", root, "--close", "2026-Q4", "--prices", p, "--revealed", "2027-01-04", "--benchmarks", BENCH_ARG]), 0)
            self.assertEqual(E.main(["--root", root]), 0)
            write(root, "picks/2026-Q4.csv", PICKS_TEXT.replace("NYSE:DDD", "NYSE:DDE"))
            self.assertEqual(E.main(["--root", root]), 1)
        finally:
            shutil.rmtree(root)

    def test_green_and_red_a_whole_close_from_the_committed_files(self):
        root = tempfile.mkdtemp()
        try:
            plant_repo(root, ON_TIME)
            p = write(root, "prices.csv", E.to_csv(prices(), E.PRICE_COLUMNS))
            self.assertEqual(E.main(["--root", root, "--close", "2026-Q4", "--prices", p, "--revealed", "2027-01-04"]), 1)  # no --benchmarks
            self.assertFalse(os.path.exists(os.path.join(root, "results", "2026-Q4.csv")))
            self.assertEqual(E.main(["--root", root, "--close", "2026-Q4", "--prices", p, "--revealed", "2027-01-04", "--benchmarks", BENCH_ARG]), 0)
            self.assertEqual(sorted(os.listdir(os.path.join(root, "results"))), ["2026-Q4.csv", "equity.svg", "summary.csv"])
            self.assertEqual(list(E.read_csv(os.path.join(root, "results", "2026-Q4.csv"))[0].keys()), E.RESULT_COLUMNS)
            self.assertEqual(E.main(["--root", root, "--close", "2026-Q4", "--prices", p, "--revealed", "2027-01-04", "--benchmarks", BENCH_ARG]), 1)  # frozen
            self.assertEqual(E.main(["--root", root]), 0)  # GREEN: the files agree
            sp = os.path.join(root, "results", "summary.csv")
            text = E.read_text(sp)
            self.assertEqual(text.split("\n")[0], ",".join(E.SUMMARY_COLUMNS))
            readme = E.read_text(os.path.join(root, "README.md"))
            self.assertIn("| [2026-Q4](results/2026-Q4.csv) | 2026-10-01 | [`FPX`](seals/2026-Q4.seal) | 2027-01-04 | 4 | -18.75% | 3500 | +1.00% | -19.75% | - |".replace("FPX", FP), readme)
            self.assertIn("| [2026-Q4](results/2026-Q4.csv) | 2026-10-01 | [`FPX`](seals/2026-Q4.seal) | 2027-01-04 | 2 | +0.00% | 503 | +2.00% | -2.00% | - |".replace("FPX", FP), readme)
            self.assertIn("Since launch, all picks: $1 is now $0.81. In all US shares of $300M or more: $1.01. Quarters won: 0 of 1.", readme)
            for planted in (("0.812500", "0.900000"), (",3500,0.010000,", ",3500,0.020000,"), (",-0.187500,", ",-0.180000,")):
                with open(sp, "w", encoding="utf-8") as f:
                    f.write(text.replace(*planted))
                self.assertEqual(E.main(["--root", root]), 1)  # RED: a summary figure that does not follow
            with open(sp, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(E.main(["--root", root]), 0)
            rp = os.path.join(root, "results", "2026-Q4.csv")
            r = E.read_text(rp)
            write(root, "results/2026-Q4.csv", r.replace(",held,1\n", ",held,0\n", 1))
            self.assertEqual(E.main(["--root", root]), 1)  # RED: a pick taken out of the S&P 500 comparison
            write(root, "results/2026-Q4.csv", r)
            os.makedirs(os.path.join(root, "notes"))
            with open(os.path.join(root, "notes", "2026-Q4.md"), "w", encoding="utf-8") as f:
                f.write("# 2026-Q4 note")
            self.assertEqual(E.main(["--root", root]), 1)  # RED: the README misses the new note link
            self.assertEqual(E.main(["--root", root, "--write"]), 0)
            svg_path = os.path.join(root, "results", "equity.svg")
            svg = E.read_text(svg_path)
            with open(svg_path, "w", encoding="utf-8", newline="") as f:
                f.write(svg.replace("#2a78d6", "#000000", 1))
            self.assertEqual(E.main(["--root", root]), 1)  # RED: the chart no longer matches the summary
            self.assertEqual(E.main(["--root", root, "--write"]), 0)
            self.assertEqual(E.read_text(svg_path), svg)  # GREEN: the same files give the same bytes
        finally:
            shutil.rmtree(root)


class SealedLate(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root)

    def close(self, seal, entry):
        plant_repo(self.root, seal)
        p = write(self.root, "prices.csv", E.to_csv(prices(entry), E.PRICE_COLUMNS))
        return E.main(["--root", self.root, "--close", "2026-Q4", "--prices", p, "--revealed", "2027-01-04", "--benchmarks", BENCH_ARG])

    def readme(self):
        return E.read_text(os.path.join(self.root, "README.md"))

    def test_green_an_open_late_portfolio_is_marked_sealed_late(self):
        write(self.root, "README.md", "x\n%s\n%s\n" % (E.START, E.END))
        write(self.root, "seals/2026-Q4.seal", LATE)
        self.assertEqual(E.main(["--root", self.root, "--write"]), 0)
        self.assertIn("| 2026-Q4 | 2026-10-07, sealed late (entry 2026-10-08) | [`FPX`](seals/2026-Q4.seal) | due 2027-01-01 | - | - | - | - | - | - |".replace("FPX", FP), self.readme())

    def test_green_a_1_4_seal_names_the_picks_only(self):
        write(self.root, "README.md", "x\n%s\n%s\n" % (E.START, E.END))
        write(self.root, "seals/2027-Q1.seal", "sha256=%s file=picks/2027-Q1.csv formation=2027-01-01 names=4 model=3.11.2 methodology=1.4\n" % SHA)
        self.assertEqual(E.main(["--root", self.root, "--write"]), 0)
        self.assertIn("| 2027-Q1 | 2027-01-01 | [`FPX`](seals/2027-Q1.seal) | due 2027-04-01 | - | - | - | - | - | - |".replace("FPX", FP), self.readme())

    def test_green_a_closed_late_portfolio_enters_on_its_day_and_is_marked(self):
        self.assertEqual(self.close(LATE, "2026-10-08"), 0)
        self.assertEqual(E.main(["--root", self.root]), 0)
        self.assertIn("| [2026-Q4](results/2026-Q4.csv) | 2026-10-07, sealed late (entry 2026-10-08) |", self.readme())

    def test_red_a_late_portfolio_whose_results_enter_on_another_day(self):
        self.assertEqual(self.close(LATE, "2026-10-01"), 1)
        self.assertFalse(os.path.exists(os.path.join(self.root, "results", "summary.csv")))

    def test_red_a_malformed_late_seal(self):
        write(self.root, "README.md", "x\n%s\n%s\n" % (E.START, E.END))
        write(self.root, "seals/2026-Q4.seal", ON_TIME.strip() + " entry_date=2026-10-08\n")
        self.assertEqual(E.main(["--root", self.root, "--write"]), 1)

    def test_green_the_chain_allows_a_late_entry_in_its_own_quarter(self):
        rows = E.chain([summary_row("2026-Q4", "2026-10-01", "2026-12-31", "0.1", "0"),
                        summary_row("2027-Q1", "2027-02-16", "2027-03-31", "0.1", "0")], {"2027-Q1": "2027-02-16"})
        self.assertEqual(rows[1]["cumulative_growth_of_1"], "1.210000")


def chain_of(values):
    keys = ("cumulative_growth_of_1", "cumulative_universe", "cumulative_sp500_picks", "cumulative_sp500")
    return [dict({"portfolio": "2026-Q%d" % (i + 1)}, **{k: E.r6(v) for k, v in zip(keys, vs)}) for i, vs in enumerate(values)]


class EquityCurve(unittest.TestCase):
    def test_green_two_panels_one_point_per_quarter_from_one_dollar(self):
        svg = E.equity_svg(chain_of([(0.965, 1.003, 1.01, 0.98), (1.128, 1.112, 1.04, 1.1), (1.105, 1.093, 1.25, 1.2)]))
        self.assertEqual((svg.count("<polyline"), svg.count("<circle")), (4, 16))
        for text in ("Start", "Growth of $1", "All picks", "All US shares of $300M or more", "Picks in the S&amp;P 500", "S&amp;P 500 (equal weight)", "$1.25"):
            self.assertIn(text, svg)

    def test_green_deterministic_and_self_contained(self):
        rows = chain_of([(1.1, 1.02, 1.05, 1.1), (1.045, 1.0302, 1.029, 1.0)])
        self.assertEqual(E.equity_svg(rows), E.equity_svg(rows))
        for banned in ("<script", "http://fonts", "https://", "@import", "href="):
            self.assertNotIn(banned, E.equity_svg(rows))


if __name__ == "__main__":
    unittest.main(verbosity=2)
