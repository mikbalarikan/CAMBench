# NX 2206 · six-part validation

CAMBench Open v0.2 replayed the cutter positions exported from six Siemens NX 2206 projects. The revised projects passed all 234 sampled regions at both densities, up from 223. The scoring code, thresholds and references stayed fixed. These in-house runs were developed with feedback from the evaluator and were kept off the public leaderboard.

| Task | Operations | Motion records | Regions before → after | Original score | Revised score | Denser sample set |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CAM-006 | 6 | 11,960 | 11 → 11 of 11 | 99.9972 | 99.9972 | 99.9976 |
| CAM-032 | 7 | 880 | 161 → 161 of 161 | 100.0000 | 100.0000 | 100.0000 |
| CAM-041 | 16 | 67,668 | 15 → 20 of 20 | 85.0534 | 99.8802 | 99.8889 |
| CAM-042 | 11 | 63,470 | 15 → 16 of 16 | 96.6578 | 99.9646 | 99.9629 |
| CAM-045 | 14 | 72,595 | 15 → 20 of 20 | 84.2289 | 99.9728 | 99.9711 |
| CAM-047 | 5 | 6,884 | 6 → 6 of 6 | 99.9959 | 99.9959 | 99.9961 |

The arithmetic mean over these six individual runs rose from 94.3222 to 99.96845. The [ten-task protocol](../PROTOCOL.md) assigns zero to each omitted task. A combined submission therefore scores 59.9810. The development scores describe these particular exports and cannot predict the performance of an independent agent.

## What changed

- **CAM-041** used four additional side orientations to reach the narrow walls of the curved openings. A final ball-end pass finished four shallow internal blends. A separate check weighted normal-offset samples by STEP face area. About 7.169 mm² of equivalent surface area remained unreached across the part. This estimate describes sample coverage, not residual volume.
- **CAM-042** gained two ball-end passes for the 0.5 mm × 45° flange chamfers. Flange removal coverage rose from 94.63% to 99.77% and near-surface coverage from 78.86% to 98.51%. Three paths were regenerated with a longer cutting edge. Rigidity needs separate verification.
- **CAM-045** gained six connection holes, rib transitions, back pockets and ring-seat finishing. An earlier path passed at standard density but failed the denser check when rapid motion crossed remaining stock. The revised approach passed both checks. On a separate 0.05 mm grid, the largest residual footprint measured 0.015 mm² on the triangular floors and 0.022 mm² on the ring seats.

## Unchanged controls

- **CAM-006** used an outer profile pass to clear stock at the ends of crossed grooves. Stock remains beyond the rear nominal face.
- **CAM-032** includes 160 hole cycles at 153 centers, with seven concentric counterbores. The blind cycles leave about 0.005 mm of programmed depth margin. Fits need independent inspection.
- **CAM-047** uses the specified 5° tilt. A vertical hole through 4 mm would displace the exit by about 0.35 mm.

## Data integrity and limits

All 59 operations were reopened in NX. Every re-exported CLSF file matched its initial export byte for byte. No operation reported gouging during generation. The native paths total 486.713 m. The largest operation-level difference between native and individually sampled path length was 0.0594%.

The individual exports contain 223,457 records. To fit the combined ZIP limit, the same CAM-042 arcs and helices were linearized with a 0.013 mm chord deviation target instead of 0.004 mm. This reduced the archive to 199,926 records. The change shortened the sampled cutting distance by 7.5346 mm across the 122 m path. The rapid distance and every region verdict stayed the same. CAM-042 scored 99.9643 in this archive. The denser replay of the combined ZIP scored 59.9815 over ten tasks.

A region passes at the [published thresholds](REPLAY.md). Some material can remain between samples. Real fixtures, holder assemblies, native stock transfer between setups, machine kinematics and drawing tolerances were not fully verified. The runs produced no machine-ready NC files.
