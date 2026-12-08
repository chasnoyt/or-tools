#!/usr/bin/env python3
"""Summarize interleaved CP-SAT timing rows written by measure_multi.py.

A row is one instance solved once by every variant, in shuffled order. A solve
is quiet when the other logical CPUs of the machine spent at most
QUIET * wall + 2 clock ticks during it (read from /proc/stat by the driver).
Two ways to pick rows for a ratio, same per-solve threshold in both:
  row   - every solve of the row is quiet (the rule the driver stops on);
  pair  - the two solves of the compared pair are quiet.
On the shared host a row of eight 9-second solves (la31) passed `row` once in
30 rows: 47 of its 240 solves were not quiet. `pair` keeps the rows where the
two compared solves are quiet whatever happened to the other six.
Ratios are taken inside a row; the interval is the distribution-free interval
for the median from order statistics (coverage printed per line).
"""
import argparse
import json
import math
import statistics
from collections import defaultdict

TRACE = ("branches", "conflicts", "integer_propagations", "binary_propagations",
         "deterministic_time", "schedule")
PAIRS = ["ref/refp", "ref/v0", "v0/v1", "v0/v2", "v0/v3", "v0/v4", "v0/v5", "v1/v4", "v4/v5",
         "v2/v3", "v1/v2"]


def rank_for(n):
    rank, tail = 0, 0.0
    for i in range(n // 2):
        tail += math.comb(n, i) / 2 ** n
        if 1 - 2 * tail < 0.95:
            break
        rank = i
    coverage = 1 - 2 * sum(math.comb(n, i) for i in range(rank + 1)) / 2 ** n
    return rank, coverage


def ratio_line(rows, slow, fast, clock):
    if len(rows) < 6:
        return {"rows": len(rows)}
    ratios = sorted(row[slow][clock] / row[fast][clock] for row in rows)
    rank, coverage = rank_for(len(ratios))
    return {"rows": len(ratios), "median": statistics.median(ratios),
            "interval": [ratios[rank], ratios[-1 - rank]], "coverage": coverage,
            "wins": sum(x > 1 for x in ratios)}


def show(item):
    if "median" not in item:
        return "%d rows, too few" % item["rows"]
    return "%.4f [%.4f, %.4f] %d/%d (%.1f%%)" % (
        item["median"], *item["interval"], item["wins"], item["rows"], 100 * item["coverage"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("logs", nargs="+")
    p.add_argument("--quiet", type=float, default=0.25)
    p.add_argument("--tick", type=float, default=0.01)
    p.add_argument("--clock", default="wall_s")
    p.add_argument("--pairs", nargs="+", default=PAIRS)
    p.add_argument("--json")
    a = p.parse_args()
    rows, traces, order = defaultdict(dict), defaultdict(set), []
    for path in a.logs:
        for line in open(path, encoding="ascii"):
            r = json.loads(line)
            traces[r["case"]].add(tuple(r[k] for k in TRACE))
            if r["kind"] == "round":
                rows[(path, r["case"], r["round"])][r["variant"]] = r
                if r["case"] not in order:
                    order.append(r["case"])
    names = sorted({v for row in rows.values() for v in row})

    def calm(r):
        return r["foreign_busy_s"] <= a.quiet * r["wall_s"] + 2 * a.tick

    report = {"quiet_solve": "foreign_busy_s <= %.2f * wall_s + 2 ticks" % a.quiet, "clock": a.clock,
              "cases": {}}
    pooled = defaultdict(list)
    for case in order:
        full = [row for (_, c, _), row in rows.items() if c == case and len(row) == len(names)]
        quiet_rows = [row for row in full if all(calm(r) for r in row.values())]
        solves = [r for row in full for r in row.values()]
        item = report["cases"][case] = {
            "rows": len(full), "quiet_rows": len(quiet_rows), "distinct_traces": len(traces[case]),
            "quiet_solves": sum(map(calm, solves)), "solves": len(solves),
            "median_ms_quiet_solves": {
                v: 1000 * statistics.median(x) for v in names
                for x in [[row[v][a.clock] for row in full if calm(row[v])]] if x},
            "ratios": {}}
        print("\n%s: rows %d, rows with all solves quiet %d, quiet solves %d/%d, search traces %d" % (
            case, len(full), len(quiet_rows), item["quiet_solves"], len(solves), len(traces[case])))
        print("  median ms over quiet solves: " +
              "  ".join("%s %.2f" % (v, t) for v, t in item["median_ms_quiet_solves"].items()))
        print("  %-9s %-44s %s" % ("slow/fast", "row rule: median [interval] wins/rows (cover)",
                                   "pair rule"))
        for pair in a.pairs:
            slow, fast = pair.split("/")
            if slow not in names or fast not in names:
                continue
            by_row = ratio_line(quiet_rows, slow, fast, a.clock)
            by_pair = ratio_line([row for row in full if calm(row[slow]) and calm(row[fast])],
                                 slow, fast, a.clock)
            every = ratio_line(full, slow, fast, a.clock)
            item["ratios"][pair] = {"row": by_row, "pair": by_pair, "all": every}
            if "median" in by_pair:
                pooled[pair].append(by_pair["median"])
            print("  %-9s %-44s %s" % (pair, show(by_row), show(by_pair)))
    if pooled:
        print("\ngeometric mean of the per-instance medians, pair rule:")
        report["geomean_pair_rule"] = {}
        for pair, values in pooled.items():
            report["geomean_pair_rule"][pair] = math.exp(sum(map(math.log, values)) / len(values))
            print("  %-9s %.4f  (%d instances)" % (pair, report["geomean_pair_rule"][pair], len(values)))
    if a.json:
        with open(a.json, "w", encoding="ascii") as f:
            json.dump(report, f, indent=1)
            f.write("\n")


if __name__ == "__main__":
    main()
