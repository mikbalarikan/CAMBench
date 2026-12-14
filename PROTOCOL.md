# CAMBench Open • run protocol v0.3.0

## What can be tested now

Choose Core 10 or experimental Extended 50 from the [development tasks](https://huggingface.co/datasets/mikbalarikan/cambench-inputs), one at a time, with a CAM system of your choice. Both fully automated and supervised runs are useful. Label them separately. Report the exact agent, CAM backend, software versions, allowed tools, elapsed time, time limit and human interventions. Use a fresh output folder per run. Never infer a successful operation from its name alone.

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

## Evaluation

[Open the submission page](https://mikbalarikan-cambench-open.hf.space/#runs) and submit the tool list and ordered motion using the [ZIP schema](docs/SUBMISSION.md). Keep native projects and verification evidence for audit. The scorer reads only the JSON data. It uses the original stock throughout all orientations and tracks removed samples across setups.

| Component | Points | Measure |
| --- | ---: | --- |
| Completion | 45 | Share of required regions reaching both sample thresholds |
| Near-surface coverage | 35 | Mean fraction of near-surface witnesses removed per region |
| Material removal | 20 | Mean fraction of requested removal samples cleared per region |

A region requires 98% removal coverage and 95% near-surface coverage when both sample types exist. A missed critical feature can be obscured by an aggregate, so check the region-level report. The overall score is the mean over the selected 10 or 50 tasks, with zero for missing or rejected tasks. A backend failure must be resolved before reporting a result. Log time and setup count separately. For exact gates, tool models, limits and sensitivity tests see [Replay](docs/REPLAY.md).

These are experimental scores. They depend on the sample set and evaluator revision. Some features are grouped using geometric envelopes. Use independent sections to review ribs, markings, angled bore exits and small blends. A high score cannot establish compliance with a drawing, safe workholding or a collision-free machine cycle. Keep assisted and autonomous results separate.

## Evidence and release checks

[The v0.3 pilot](docs/V03.md) covers Core 10. The 40 additional tasks have input and replay transport checks only. All ten original tasks have [native NX validation runs](docs/NX-TEN.md). CAM-001, CAM-013 and CAM-050 also have two synthetic strategies each and negative controls at two densities. [CAM-009](docs/NX-009.md) has a native NX trial. [Six additional native NX trials](docs/NX-BATCH.md) cover the remaining tasks. Review the limitations of the rib, flange and curved opening checks before using scores as a general measure of agent accuracy. A production installation needs its own sign-in, isolation and durable storage checks.
