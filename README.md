# Reproduce the CP-SAT NoOverlap precedence sweep comparison

The 22 models in models/ (ft06, la01-la20, la31) use the public JSPLIB job shops at https://github.com/tamy0612/JSPLIB/tree/eea2b60dd7e2f5c907ff7302662c61812eb7efdf . Each file is a standalone text-format CpModelProto with fixed-duration intervals, job precedences, one NoOverlap per machine, and makespan minimization.

The measurements in the pull request description used OR-Tools f77fdd338a6d636160db1395eb089d6bd52f6c4f. Apply the two patches to the checkout. Run the upstream test using:

    bazel test //ortools/sat:disjunctive_test --test_output=errors

To solve a model, use each build's sat_runner, for example:

    sat_runner --input=models/la31.pb.txt --params="num_workers:1 random_seed:1 log_search_progress:true"

Expected optima of the six instances of the first series are ft06=55, la11=1222, la12=1039, la13=1150, la16=945, la31=1784. The archived measurements time SolveWithParameters in a C++ driver from call to return. Each solve uses a fresh process, with model parsing and process startup outside the timer. Use the same compiler, linker object order, CPU affinity and solver configuration for both builds, interleave runs, and verify the returned status and objective.

Recalculate the table of paired ratios from the original measurement rows with Python 3:

    python analyze.py results/family-b.jsonl results/controls-b.jsonl --pairs v0/v4

Use the pair-rule column. v0 is the original core and v4 includes both sweep changes. A solve is quiet if other logical CPUs accrued at most 0.25 times the wall time plus two clock ticks. The Before/After columns use the median of each build's quiet solves. Ratios use rows in which both compared solves were quiet. The other variant IDs are controls.

results/trace.json summarizes the 40 Lawrence search-equivalence checks with a 1000-conflict limit. results/fuzz.json covers 200000 random small NoOverlap root-propagation cases. results/unit-sweep-optional.json records the final 21-test suite on the original core, the candidate and three controls that deliberately move an edited boundary.

The two patch files are the source diff of the pull request: sweep-plus-ranks.patch changes disjunctive.cc and sweep-boundary-test.patch changes disjunctive_test.cc.

Recalculate the la01-la20 table and totals from the second series with:

    python analyze_total.py results/la01-la20-sweep.jsonl

In that file c0 is the original core, c1 the DisjunctiveSimplePrecedences part alone and c4 the candidate with both changes. The series interleaved five cores in every row; the solves of two cores that carry an unrelated change are not in this file. The series total is the sum of the per-instance medians of quiet solves; its interval resamples the quiet pairs of each instance.
