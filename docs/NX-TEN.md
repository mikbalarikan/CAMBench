# Ten NX projects in one submission

CAMBench Open v0.2.1 processed 341,275 positions from 94 operations in Siemens NX 2206. The mean score was **99.9530 / 100** on the standard reference and **99.9506** on a denser independent sampling of the same targets. All 281 region thresholds passed at both densities.

This is an assisted development check. We used feedback from the evaluator to refine paths. The results cannot establish how well an autonomous agent generalizes to unseen tasks. We did not submit these runs to the public leaderboard.

## Reproduction checks

1. Reopen the ten saved CAM projects and export each operation in Program Order with the [NX exporter](NX-EXPORT.md). All 94 metric CLSF files matched the original captures byte for byte.
2. Convert tool positions to the original STEP frame using the recorded tool assemblies. Check motion counts, tool axes and rapid flags against the individual trials. Preserve the original sampling for every task.
3. Run the complete ZIP through the evaluation worker twice with different sampling densities. All ten scores matched their respective individual runs at both densities.
4. Run the same archive on the private Hugging Face staging service. Confirm the standard score and per-task results. Verify report isolation and recovery after a restart.

| Task | Operations | Positions | Regions passed | Standard | Dense |
|---|---:|---:|---:|---:|---:|
| CAM-001 | 6 | 20,795 | 3/3 | 100.0000 | 100.0000 |
| CAM-006 | 6 | 11,960 | 11/11 | 99.9972 | 99.9976 |
| CAM-009 | 8 | 21,281 | 14/14 | 99.9408 | 99.9376 |
| CAM-013 | 11 | 14,378 | 17/17 | 99.9682 | 99.9635 |
| CAM-032 | 7 | 880 | 161/161 | 100.0000 | 100.0000 |
| CAM-041 | 16 | 67,668 | 20/20 | 99.8802 | 99.8889 |
| CAM-042 | 11 | 63,470 | 16/16 | 99.9646 | 99.9629 |
| CAM-045 | 14 | 72,595 | 20/20 | 99.9728 | 99.9711 |
| CAM-047 | 5 | 6,884 | 6/6 | 99.9959 | 99.9961 |
| CAM-050 | 10 | 61,364 | 13/13 | 99.8105 | 99.7887 |

## What the scores leave open

- CAM-001 preserves the two distinct slot widths. The simulated process omits finishing treatments.
- CAM-009 retains up to about 0.234 mm of vertical stock on the conical feature in the sampled check.
- CAM-013 passes the region checks with some stock remaining at the step walls. The replay cannot certify H7 fits or M3 threads.
- CAM-050 preserves the four 0.90 mm magnet floors in section. One drill path retraces an opening made earlier. We did not confirm native in-process stock transfer between its four orientations.

The [replay](REPLAY.md) samples geometry. Results do not certify fixture clearance, physical holders, machine kinematics, tolerances or safe NC programs. The public release includes the exporter and aggregate measurements. The development paths and evaluation references stay private.

## Resource limits

The [submission format](SUBMISSION.md) remains compatible with v0.2. The parser accepted a synthetic archive with 1,000,000 positions and rejected a task at position 100,001. This boundary test covers parsing only. The hosted geometric replay used the real 341,275-position archive. Upload size, expanded size and runtime limits still apply.
