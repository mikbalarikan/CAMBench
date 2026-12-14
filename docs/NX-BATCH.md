# NX 2206 · six-part validation

The release candidate processed six more native Siemens NX 2206 projects. Each project was saved and reopened. All 40 operations retained their paths. Re-exported CLSF files matched their initial exports byte for byte. No operation reported a gouge in its generation check. These results apply to the recorded tool definitions and the simulated geometry.

| Task | Operations | Motion records | Regions passed | Score | Denser sample set |
| --- | ---: | ---: | ---: | ---: | ---: |
| CAM-006 | 6 | 11,960 | 11/11 | 99.9972 | 99.9976 |
| CAM-032 | 7 | 880 | 161/161 | 100.0000 | 100.0000 |
| CAM-041 | 6 | 51,232 | 15/20 | 85.0534 | 85.0267 |
| CAM-042 | 9 | 62,990 | 15/16 | 96.6578 | 96.6582 |
| CAM-045 | 7 | 66,220 | 15/20 | 84.2289 | 84.2342 |
| CAM-047 | 5 | 6,884 | 6/6 | 99.9959 | 99.9961 |

These runs are development checks. Their six-task average is 94.3222. Under the [ten-task protocol](../PROTOCOL.md), omitting four tasks gives 56.5933. Neither figure is a ranking for an independent agent.

## Observations

- **CAM-006**. An outer profiling operation cleared side stock that affected the ends of the crossed channels. A smaller groove cutter alone had little effect. The nominal holes reach the rear face, with allowance remaining in the blank.
- **CAM-032**. The 160 hole cycles correspond to 153 distinct centers and seven intentional counterbore overlaps. The checks found no missing or duplicate centers. The blind cycles leave about 0.005 mm of programmed depth margin. The score does not certify H7 or K7 fits.
- **CAM-041**. The hole groups passed. All four curved opening regions and the arm profile were below threshold. Planar floor checks alone would miss incomplete transitions.
- **CAM-042**. Three fixed directions cover the main opening and orthogonal flange features. The flange reached 94.63% removal coverage and 78.86% witness coverage. A previous overlong profile path was rejected for holder contact.
- **CAM-045**. All five rib regions missed the thresholds. These broad regions include material outside flat pocket floors. Further subdivision could distinguish leftover side stock from corner access. The end ring's 10 mm bore was included as a separate operation even though this revision does not score it.
- **CAM-047**. The tilted holes follow the 5° axis relative to Z. Drilling vertically through 4 mm would displace the exit by about 0.35 mm. A ball-end finishing pass improved edge coverage.

## Data integrity

The original exports contain 200,166 positions. For the combined test archive, 251 intermediate points were removed only where both adjacent motions had matching modes, tools and axes and continued along the exact same line in the same direction. All start records and direction changes were retained. The resulting 199,915 records meet the submission limit. Replaying the compact and full versions gave identical task scores, region counts, cutting distances and rapid distances at report precision. The largest operation-level difference between sampled and native total distance was 0.0447%.

The largest observed change between the reference densities was 0.0267 points. Sampling can miss local deviations. The setup changes assume valid part registration. Physical fixtures, holder assemblies, stock transfer between native NX setups, machine kinematics and drawing tolerances were not fully verified. No machine-ready NC files were generated.
