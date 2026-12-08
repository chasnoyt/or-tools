# Job shops closed at the scheduling relaxation lower bound: models, timings, checks

The models in models/ are Lawrence la01-la20 from the public JSPLIB job shops at https://github.com/tamy0612/JSPLIB/tree/eea2b60dd7e2f5c907ff7302662c61812eb7efdf . Each file is a standalone text-format CpModelProto: one fixed-size interval per operation with end = start + size, one NoOverlap per machine, one precedence chain per job ending at the makespan variable, makespan minimization. models-separate-end/la11.pb.txt is la11 with a separate end variable per operation, tied by end - start = size as a linear constraint, and a makespan variable bounded below by every end.

To solve a model:

    sat_runner --input=models/la11.pb.txt --params="log_search_progress:true"

With the change la05, la06, la09, la10, la11, la13 and la14 are solved to optimality with no branch.

Cores: c0r is the original core, cr the core with the change, both built from OR-Tools f77fdd338a6d636160db1395eb089d6bd52f6c4f with the same link order (the four touched source files are the same in the PR base). Linux x86-64, 4 logical CPUs, GCC 14.2 -O3.

results/la01-la20-1-worker.jsonl and results/la01-la20-default-workers.jsonl hold the timed solves with num_workers 1 and with the default number of workers; results/la31-*.jsonl the same for la31. A round solves every instance once with each core, in random order, in a new process, seed 1, to proven optimality; every schedule is checked against the published optimum. A solve is quiet if the rest of the machine accrued at most a quarter of its wall time plus four clock ticks of CPU; ratios use rows where both solves are quiet. The series total is the sum of the per-instance medians; its interval resamples the quiet pairs of each instance. Recompute with Python 3:

    python analyze_workers.py results/la01-la20-default-workers.jsonl --base c0r

results/trace-la01-la40.json compares c0r and cr on la01-la40 with one worker and a 1000-conflict limit: status, objective, bound, branches, conflicts, propagation counters, deterministic time and solution; trace-la01-la40-compare.json lists the 7 instances closed without branching and, for the other 33, the deterministic-time difference (every other field is equal).

results/separate-end-variable.json: la01-la40 in the separate-end form, one worker, 1000-conflict limit, then 5 solves each with 1 and with the default number of workers on the closed instances (measured while another series ran on the machine, so the times are indicative only).

results/tests/: the new tests on cr, on c0r and on a core whose bound is raised by one (expected to fail), the whole scheduling_local_search_test on cr, and the whole cp_model_solver_test on c0r and cr (ViolationLsFindsAndImprovesSolutions fails on both cores; the new test fails on c0r). The solver test was compiled into a copy of cp_model_solver_test.cc, so its line numbers differ from the PR.

single-worker-version/ holds the results of the earlier version of this PR.
