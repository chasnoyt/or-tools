#!/usr/bin/env python3
"""Whole-series totals from a measure_total.py log.

For every instance and variant: median wall time over the solves that pass the
quiet rule. The series total is the sum of those medians. A comparison of two
variants uses only the rows in which both of their solves were quiet. The
interval of a total ratio comes from resampling those rows per instance. The
search trace (status, objective, bound, branches, conflicts, both propagation
counters, deterministic time, schedule) is compared across variants and runs.

  python analyze_total.py total-c.jsonl [--json total-c.analysis.json]
"""
import argparse
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

TRACE = ("status", "objective", "bound", "branches", "conflicts", "integer_propagations",
         "binary_propagations", "deterministic_time", "schedule")
QUIET, TICK = 0.25, 100


def quiet(r):
    return r["foreign_busy_s"] <= QUIET * r["wall_s"] + 2 / TICK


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
    names, cases = header["names"], header["cases"]
    solves = [r for r in rows if r["kind"] in ("warmup", "round")]
    timed = [r for r in solves if r["kind"] == "round"]
    by = defaultdict(dict)  # (case, round) -> variant -> solve
    for r in timed:
        assert r["variant"] not in by[r["case"], r["round"]]
        by[r["case"], r["round"]][r["variant"]] = r
    complete = {k: v for k, v in by.items() if len(v) == len(names)}
    rounds = sorted({k[1] for k in complete})
    out = {"log": a.log.name, "clock": a.clock, "names": names, "cases": cases, "cores": header["cores"],
           "rounds_complete": len(rounds), "solves_timed": len(timed),
           "solves_not_quiet": sum(not quiet(r) for r in timed), "trace": {}, "instances": {},
           "totals": {}}

    # Search traces: one per (case, variant) over every run, and equality classes per case.
    traces = defaultdict(set)
    for r in solves:
        traces[r["case"], r["variant"]].add(tuple(r[k] for k in TRACE))
    assert all(len(v) == 1 for v in traces.values()), "a variant changed its trace between runs"
    branches = {k: next(iter(v))[TRACE.index("branches")] for k, v in traces.items()}
    for case in cases:
        groups = defaultdict(list)
        for v in names:
            groups[next(iter(traces[case, v]))].append(v)
        out["trace"][case] = sorted(groups.values())
    print("solves", len(timed), "not quiet", out["solves_not_quiet"], "complete rounds", len(rounds))

    def paired(case, left, right):
        return [(row[left][a.clock], row[right][a.clock]) for (c, _), row in sorted(complete.items())
                if c == case and quiet(row[left]) and quiet(row[right])]

    med = {}
    for case in cases:
        item = out["instances"][case] = {"branches": {v: branches[case, v] for v in names}, "median_ms": {},
                                         "quiet_solves": {}, "ratio": {}}
        for v in names:
            ts = [r[a.clock] for r in timed if r["case"] == case and r["variant"] == v and quiet(r)]
            assert ts, (case, v, "no quiet solve")
            med[case, v] = statistics.median(ts)
            item["median_ms"][v], item["quiet_solves"][v] = round(1000 * med[case, v], 3), len(ts)
        for v in names:
            if v == a.base:
                continue
            pairs = paired(case, a.base, v)
            if len(pairs) < 6:
                item["ratio"][v] = {"pairs": len(pairs)}
                continue
            ratios = sorted(x / y for x, y in pairs)
            k = interval_rank(len(ratios))
            item["ratio"][v] = {"pairs": len(ratios), "median": statistics.median(ratios),
                                "interval": [ratios[k], ratios[-1 - k]], "wins": sum(x > 1 for x in ratios)}

    print("\nper instance: median ms (quiet solves), ratio %s/variant with ~95%% interval" % a.base)
    print("%-5s %9s" % ("case", a.base) + "".join("  %9s %-22s" % (v, "ratio") for v in names if v != a.base))
    for case in cases:
        item = out["instances"][case]
        line = "%-5s %9.2f" % (case, item["median_ms"][a.base])
        for v in names:
            if v == a.base:
                continue
            r = item["ratio"][v]
            text = ("%.3f [%.3f,%.3f] %d/%d" % (r["median"], *r["interval"], r["wins"], r["pairs"])
                    if "median" in r else "pairs %d" % r["pairs"])
            line += "  %9.2f %-22s" % (item["median_ms"][v], text)
        print(line)

    # Totals: sum of per-instance medians; ratio interval by resampling paired quiet rows.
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
            print("  %-4s %.4f  no quiet pair yet on %s" % (v, total, sorted(c for c in cases if not pairs[c])))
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

    # Whole rounds: totals of the rounds in which every solve was quiet.
    whole = [k for k in rounds if all((c, k) in complete and all(quiet(complete[c, k][v]) for v in names)
                                      for c in cases)]
    out["whole_quiet_rounds"] = len(whole)
    if whole:
        print("\nrounds with every solve quiet: %d; total ratio %s/variant per round" % (len(whole), a.base))
        for v in names:
            if v == a.base:
                continue
            ratios = sorted(sum(complete[c, k][a.base][a.clock] for c in cases) /
                            sum(complete[c, k][v][a.clock] for c in cases) for k in whole)
            out["totals"][v]["whole_round_ratio"] = {"rounds": len(ratios),"median": statistics.median(ratios), "min": ratios[0],
                                                     "max": ratios[-1], "wins": sum(x > 1 for x in ratios)}
            print("  %-4s median %.4f min %.4f max %.4f wins %d/%d"
                  % (v, statistics.median(ratios), ratios[0], ratios[-1], sum(x > 1 for x in ratios), len(ratios)))

    # The same comparison without deterministic_time: a patch may charge its own work to
    # that clock without touching the search.
    core = [i for i, k in enumerate(TRACE) if k != "deterministic_time"]
    out["trace_without_deterministic_time"] = {}
    for case in cases:
        groups = defaultdict(list)
        for v in names:
            full = next(iter(traces[case, v]))
            groups[tuple(full[i] for i in core)].append(v)
        out["trace_without_deterministic_time"][case] = sorted(groups.values())
    one = [c for c in cases if len(out["trace"][c]) == 1]
    clock_only = [c for c in cases if len(out["trace"][c]) > 1
                  and len(out["trace_without_deterministic_time"][c]) == 1]
    other = [c for c in cases if len(out["trace_without_deterministic_time"][c]) > 1]
    print("\nsearch trace: one class on %d instances; only deterministic_time differs on %d %s"
          % (len(one), len(clock_only), clock_only))
    for case in other:
        print("  %-5s %s branches %s" % (case, out["trace_without_deterministic_time"][case],
                                         {v: branches[case, v] for v in names}))
    if a.json:
        a.json.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
