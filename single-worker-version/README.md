Results of the earlier, single-worker version of the change (commit c0b868e of the PR); the models are in ../models.

# Job shops closed at the machine workload bound: models, timings, checks

The models in models/ are Lawrence la01-la20 from the public JSPLIB job shops at https://github.com/tamy0612/JSPLIB/tree/eea2b60dd7e2f5c907ff7302662c61812eb7efdf . Each file is a standalone text-format CpModelProto: one fixed-size interval per operation with end = start + size, one NoOverlap per machine, one precedence chain per job ending at the makespan variable, makespan minimization.

To solve a model:

    sat_runner --input=models/la11.pb.txt --params="num_workers:1 random_seed:1 log_search_progress:true"

With the change the log shows "Closed job shop at the machine workload bound." on la05, la06, la10, la11, la13 and la14.

results/la01-la20-workload.jsonl holds the timed solves: c0 is the original core, cw the core with the change, both built from OR-Tools f77fdd338a6d636160db1395eb089d6bd52f6c4f (cp_model_solver.cc is the same in the PR base). Every row solves one instance once with each core, in random order, in a new process, one worker pinned to one CPU, seed 1, to proven optimality. Rows with other cores of the same series were removed. Recompute the table and the series total with Python 3:

    python analyze_total.py results/la01-la20-workload.jsonl --base c0

A solve is quiet if the other logical CPUs accrued at most a quarter of its wall time plus two clock ticks; ratios use rows where both solves are quiet. The series total is the sum of the per-instance medians; its interval resamples the quiet pairs of each instance.

results/trace.json compares, on la01-la40 with a 1000-conflict limit, the measured core (cw) with the core built from the PR source (cx): status, objective, bound, branches, conflicts, propagation counters, deterministic time and solution.

results/unit-*.json are the runs of the new test SolveCpModelTest.JobShopAtMachineWorkloadBound on the original core (c0), the PR core (cx) and a core whose bound is replaced by the total duration (cm, expected to fail), and of the whole cp_model_solver_test on c0 and cx.
