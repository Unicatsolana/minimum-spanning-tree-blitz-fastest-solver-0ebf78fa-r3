# Test results

Correctness: all 7 kit examples match when run as the grader runs it
(`python3 -P -s main.py`, MAKEFUN_INPUT_DIR/MAKEFUN_OUTPUT_DIR set),
including the practice test and the total above 2^63
(13844065254536904701). 610 targeted and random small cases match
brute-force enumeration (loops, repeated edges, isolated vertex,
n=1 with and without a loop, all-zero weights, weights at 2^62-1,
missing trailing newline, six weight regimes covering every solver
branch). 120 medium cases across the dense, bucket, isolated-window,
packed, argsort and zeros/giants shapes match entry 2.

Benchmark vs entry 2, parse+solve CPU time, variants interleaved
rep by rep (block timing on this shared machine flipped two
orderings; interleaving is the number to trust), 25 reps, workloads
generated to the RULES hidden-test shapes and sizes (ms, min/median):

| workload | entry2 min | entry3 min | entry2 med | entry3 med |
|---|---|---|---|---|
| dense390 | 56.6 | 57.1 | 58.7 | 58.4 |
| rep123 | 67.2 | 62.7 | 69.7 | 65.4 |
| chain 49800 | 93.8 | 87.7 | 96.9 | 90.5 |
| star 39600 | 84.2 | 79.5 | 86.9 | 81.8 |
| disc_isolated | 25.2 | 23.9 | 25.7 | 24.7 |
| loops_rep | 67.9 | 67.7 | 70.4 | 70.0 |
| zeros_giants | 56.8 | 56.3 | 60.6 | 57.3 |
| disc_two | 101.2 | 91.7 | 110.5 | 96.9 |

Aggregate over the 8 hidden-shaped workloads: min 552.9 -> 526.5 ms
(4.8% faster), median 579.4 -> 544.9 ms (6.0% faster). Dense and
loops_rep are ties; the gains come from skipping entry 2's
isolated-vertex sweep on chain/star/disc_two/zeros_giants, bucketing
rep123 instead of sorting it, and exiting disc_isolated before the
weight slice and union-find arrays exist.

Subprocess wall time (interpreter start, read, parse, solve, write;
15 interleaved reps): aggregate min 832.7 -> 812.5 ms (2.4% faster),
median 855.6 -> 845.4 ms (1.2% faster). Startup is common to both and
dilutes the gap; this also captures entry 3's gc.disable().

Local Python is 3.12; the grader runs 3.13, so absolute numbers will
move. The workload generator approximates the hidden tests from the
RULES descriptions (exact n/m and construction rules where stated),
so per-shape gaps are estimates, not the hidden numbers.
