# CAMBench Open • run protocol v0.1

## What can be tested now

Use the ten [development tasks](https://huggingface.co/datasets/mikbalarikan/cambench-inputs), one at a time, with a CAM system of your choice. Both fully automated and supervised runs are useful. Label them separately. Report the exact agent, CAM backend, software versions, allowed tools, elapsed time, time limit and human interventions. Use a fresh output folder per run. Never infer a successful operation from its name alone.

The target and stock are supplied in the same model frame in millimetres. Keep them aligned. The first setup uses the specified axes and origin, with Y = Z × X. Additional fixed orientations may be needed. Transfer the remaining stock into each subsequent setup. Explain the workholding and cutter access assumptions. STEP controls geometry for this experiment. Log any differences with the drawing. Limit threaded features to the pilot holes. Keep the work in simulation.

### Evidence to retain

| Item | Minimum evidence |
| --- | --- |
| Project | Native CAM project with reproducible operations |
| Setups | Origins, axis directions, stock transfer and fixture assumptions |
| Tools | Cutter and holder geometry, offsets, reach and cutting parameters |
| Motion | Ordered cutter locations with units, tool, setup and cut or rapid mode |
| Verification | Remaining stock, protected features, gouge and interference reports |
| Exceptions | Incomplete features, unverified checks and blockers |

Use **complete** only if all requested features have generated cutting motion and supporting verification. Use **partial** for unfinished work, **blocked** for execution constraints. The input checker only verifies the published ZIP.

## Proposed scoring for a future release

The nominal model is public. A reliable score requires independent replay of the submitted motion against a common stock. A participant's final solid or self-reported gouge count is insufficient. The following specification is provisional and no official scores are available yet.

1. Publish versioned tooling, workholding geometry, operation regions and tolerances for each setup. Normalize cutter locations to the part frame and validate the submitted data. Do not run participant code.
2. Subtract swept cutter volumes from the stock in order. Carry the remaining solid into each setup. Reject absent cutting motion, critical overcuts outside the agreed tolerance envelope, verified collisions and rapid moves through stock. Investigate simulator failures separately.
3. Evaluate each required feature in its region. Weight features independently so a large pocket cannot conceal missed small holes. Protect the entire nominal body against overcut. Exclude unrequested regions from residual stock penalties.

| Proposed component | Points | Example |
| --- | ---: | --- |
| Required feature completion | 45 | CAM-032 checks distinct hole locations and counterbores |
| Dimensional accuracy | 35 | CAM-047 checks hole axes and exit positions |
| Residual stock | 20 | CAM-045 checks the triangular pockets individually |

The proposed overall score is the mean over ten tasks, with missing submissions counted as zero. Publish task-level details alongside the mean. Track time, path length and setups separately until the machine model is standardized. A future verification badge could recognize reproduction of the toolpaths from the native project.

## Calibration targets

Start with CAM-001, CAM-013 and CAM-050. Compare two valid strategies per task and negative controls including empty motion, missing features, inverted axes, excess depth, lost stock between setups and collisions. Repeat at two simulation resolutions and publish sensitivity and failure cases before opening ranked submissions.
