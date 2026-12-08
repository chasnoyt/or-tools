#!/usr/bin/env python3
"""Series totals from a measure_workers.py log (several workers).

The same arithmetic as analyze_total.py: per instance and variant the median
wall time of quiet solves; the series total is the sum of those medians; a
comparison uses only rows in which both solves were quiet, and the interval of
the total ratio comes from resampling those rows per instance. Search traces
are not compared: multi-worker search is not deterministic. Branches are shown
as the median over solves.

  python analyze_workers.py workers-4.jsonl [--base c0] [--json out.json]
"""
import argparse
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path


def interval_rank(n):
    rank, tail = 0, 0.0
    for i in range(n // 2):
        tail += math.comb(n, i) / 2 ** n
        if 1 - 2 * tail < 0.95:
            break
        rank = i
    return rank


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path)
    p.add_argument("--base", default="c0")
    p.add_argument("--clock", default="wall_s")
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    rows = [json.loads(s) for s in a.log.read_text().splitlines() if s.strip()]
    header = rows[0]
    assert header["kind"] == "header"
    rule = header["quiet_rule"].split()
    share, slack = float(rule[2]), int(rule[6]) / 100

    def quiet(r):
        return r["foreign_busy_s"] <= share * r["wall_s"] + slack

    names, cases = header["names"], header["cases"]
    timed = [r for r in rows if r["kind"] == "round"]
    by = defaultdict(dict)
    for r in timed:
        assert r["variant"] not in by[r["case"], r["round"]]
        by[r["case"], r["round"]][r["variant"]] = r
    complete = {k: v for k, v in by.items() if len(v) == len(names)}
    out = {"log": a.log.name, "workers": header["workers"], "names": names, "cases": cases,
           "cores": header["cores"], "solves_timed": len(timed),
           "solves_not_quiet": sum(not quiet(r) for r in timed), "instances": {}, "totals": {}}
    print("workers", header["workers"], "solves", len(timed), "not quiet", out["solves_not_quiet"])

    def paired(case, left, right):
        return [(row[left][a.clock], row[right][a.clock]) for (c, _), row in sorted(complete.items())
                if c == case and quiet(row[left]) and quiet(row[right])]

    med = {}
    print("\nper instance: median ms, median branches, ratio %s/variant with ~95%% interval" % a.base)
    for case in cases:
        item = out["instances"][case] = {"median_ms": {}, "median_branches": {}, "quiet_solves": {},
                                         "ratio": {}}
        line = "%-5s" % case
        for v in names:
            sel = [r for r in timed if r["case"] == case and r["variant"] == v and quiet(r)]
            assert sel, (case, v, "no quiet solve")
            med[case, v] = statistics.median(r[a.clock] for r in sel)
            item["median_ms"][v] = round(1000 * med[case, v], 3)
            item["median_branches"][v] = statistics.median(r["branches"] for r in sel)
            item["quiet_solves"][v] = len(sel)
            text = ""
            if v != a.base:
                pairs = paired(case, a.base, v)
                ratios = sorted(x / y for x, y in pairs)
                if len(ratios) >= 6:
                    k = interval_rank(len(ratios))
                    item["ratio"][v] = {"pairs": len(ratios), "median": statistics.median(ratios),
                                        "interval": [ratios[k], ratios[-1 - k]],
                                        "wins": sum(x > 1 for x in ratios)}
                    text = " %.3f [%.3f,%.3f] %d/%d" % (item["ratio"][v]["median"],
                                                       *item["ratio"][v]["interval"],
                                                       item["ratio"][v]["wins"], len(ratios))
            line += "  %s %8.2f b%-7g%s" % (v, item["median_ms"][v], item["median_branches"][v], text)
        print(line)

    rng = random.Random(20261208)
    print("\nseries total, s (sum of per-instance medians of quiet solves)")
    for v in names:
        total = sum(med[c, v] for c in cases)
        item = out["totals"][v] = {"sum_of_medians_s": round(total, 6)}
        if v == a.base:
            print("  %-4s %.4f" % (v, total))
            continue
        pairs = {c: paired(c, a.base, v) for c in cases}
        item["min_pairs"] = min(len(x) for x in pairs.values())
        if item["min_pairs"] == 0:
            print("  %-4s %.4f  no quiet pair on %s" % (v, total, sorted(c for c in cases if not pairs[c])))
            continue
        base_sum = sum(statistics.median(x for x, _ in pairs[c]) for c in cases)
        var_sum = sum(statistics.median(y for _, y in pairs[c]) for c in cases)
        boot = []
        for _ in range(4000):
            b = v_ = 0.0
            for c in cases:
                sample = rng.choices(pairs[c], k=len(pairs[c]))
                b += statistics.median(x for x, _ in sample)
                v_ += statistics.median(y for _, y in sample)
            boot.append(v_ / b)
        boot.sort()
        lo, hi = boot[int(0.025 * len(boot))], boot[int(0.975 * len(boot)) - 1]
        diff = {c: statistics.median(y for _, y in pairs[c]) - statistics.median(x for x, _ in pairs[c])
                for c in cases}
        item.update(paired_base_s=round(base_sum, 6), paired_variant_s=round(var_sum, 6),
                    change_percent=round(100 * (var_sum / base_sum - 1), 3),
                    change_interval_percent=[round(100 * (lo - 1), 3), round(100 * (hi - 1), 3)],
                    saved_ms=round(-1000 * sum(d for d in diff.values() if d < 0), 2),
                    added_ms=round(1000 * sum(d for d in diff.values() if d > 0), 2),
                    slower_instances=sorted(c for c, d in diff.items() if d > 0))
        print("  %-4s %.4f  paired %.4f -> %.4f  %+.2f%% [%+.2f, %+.2f]  saved %.1f ms, added %.1f ms on %d"
              % (v, total, base_sum, var_sum, item["change_percent"], *item["change_interval_percent"],
                 item["saved_ms"], item["added_ms"], len(item["slower_instances"])))
    if a.json:
        a.json.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
