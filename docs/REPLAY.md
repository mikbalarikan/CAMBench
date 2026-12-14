# CAMBench Open · Replay v0.3.0

The evaluator checks the ordered tool motions described in [Submission](SUBMISSION.md). It replays the same initial blank for every participant. Each task has a fixed set of stock samples and target features. A higher score means the submitted geometry removed more of the requested material while passing the sampled collision checks.

**Use this score for simulation and comparison only.** A passing path can still leave stock or cause a collision between samples. Setup transitions, fixtures, machine limits, feeds, cutting forces, tool deflection and the fit of the declared tool assembly on a real machine remain outside this model. The score cannot certify a finished part or authorize machine operation.

Core uses a shared set of stock points for collision detection across both sensitivity runs. The active scoring mask determines coverage. Extended adds sampled outer faces, profile regions and detected bores. See [validation scope](V03.md).

## From motion to swept volume

1. Convert each tool position to the supplied STEP frame, in millimetres. The tool axis points from the tip to the holder. Every segment is a straight translation at a fixed orientation. The destination record sets its mode.
2. Open an operation with `start`. Keep the tool ID and axis vector constant until the next operation. Put both the first and last tip of each block on or above the support plane of the **original** stock box along the tool axis. For unit axis **a**, admissible tips **p** satisfy **a** · **p** ≥ max(**a** · **corner**) over the eight box corners. For example, a +Z block must retract to at least the original top Z. There is no implied cutting or travel between separate blocks.
3. Use the specified first setup for the first block that actually removes a stock sample. Air moves cannot satisfy this check. Every block must align with a permitted direction within 1°. All 50 tasks allow ±X, ±Y and ±Z. CAM-047 also allows the two opposite directions on the line through `[0, -0.08715574, 0.99619470]`. For the 40 additions the reference also permits indexed directions extracted from internal cylindrical faces. Initial contact follows the signed task Z direction. The service checks tool direction. Participants handle the transform from their setup origin and local X axis.
4. For each fixed direction, rotate the stock into a local frame whose +Z points along the axis. A spatial grid narrows the candidate samples for every segment. For each candidate, clip the segment by the axial extent of the tool component and minimize a quadratic distance inequality over that time interval. This tests the entire segment, including ramps and plunges, without a fixed time step.
5. Mark each sample removed at most once. Preserve that state across operations and orientations. Recutting an empty region earns no extra credit. A rapid can retrace a previously cleared path.

| First cutting direction | Tasks |
|---|---|
| +X | CAM-013, CAM-032, CAM-042 |
| +Y | CAM-001, CAM-006, CAM-041, CAM-045 |
| +Z | CAM-009, CAM-047, CAM-050 |

The flat mill is a cylinder. The ball mill has a lower hemisphere with its centre one radius above the supplied tip. The drill has a conical point whose height equals the radius divided by the tangent of half the included angle. A 180° drill has a flat end. The full tip must fit within the flute length. Above a shaped tip, the cutting cylinder extends to the stated flute length, measured from the lowest point. A non-cutting shank of cutter diameter extends from there to the stickout distance. A cylindrical holder of the declared diameter extends indefinitely above the stickout plane. This conservative holder model may reject paths that a tapered holder would clear.

### Rejection and diagnostics

The task receives zero if the path cuts a protected sample, rapids through remaining material, pushes the shank or holder into remaining material, cuts new material laterally with a drill, or removes no requested sample. A drill may travel laterally through cleared space. Invalid setups, missing retracts and excessive replay workloads also reject a task. An accepted task can still be partial.

When available, `metrics.motion_line` identifies the **one-based** motion record at the end of the offending segment, or the record associated with a block error. The public report lists up to five regions with the lowest combined coverage. Only trusted, offline debugging may enable `debug=True` to view private reference labels and a collision sample. Reference loading errors propagate to the service as infrastructure failures.

## Scoring

Each task uses a fixed set of points sampled from the original blank. Offline reference generation uses the nominal STEP surface and signed distances to its tessellation. The sample set includes uniform stock points, extra points inside cylindrical features and samples near individual faces. Region masks assign requested features their own scores. Samples inside the nominal material are protected across the whole part, including outside the requested regions.

| Role | Purpose |
|---|---|
| 0 | Stock available for cutting and collision checks. No score for removal |
| 1 | Protected material more than 0.085 mm inside the nominal surface |
| 2 | Requested removal samples more than 0.055 mm outside the nominal surface |
| 3 | Dimensional witnesses placed 0.115 mm outward from sampled faces and retained where signed distance exceeds 0.085 mm inside a requested region |

Role 3 takes precedence over role 2. The distances define sampling bands for this benchmark. They do not specify drawing tolerances. Near-surface sampling emphasizes small departures from intended walls and floors. Its density varies with the geometry, so removal coverage does not measure physical volume or a maximum dimensional deviation.

For each region, compute **R** as the fraction of role 2 samples removed and **W** as the fraction of role 3 samples removed. A region is complete when **R ≥ 98%** and **W ≥ 95%**. Each region has equal weight, regardless of sample count. If a reference omits one sample class in a region, omit that class from the relevant mean and apply the completion test to the available class.

```text
task score = 45 × fraction of complete regions
           + 35 × mean W
           + 20 × mean R
```

Fractions range from zero to one. The evaluator rounds only the final task score to four decimal places. The 10- or 50-task aggregate includes zeros for missing tasks. Motion length and block count are reported separately. Only regions included in the task mask contribute to the score. Unscored residual material can still block access. Inspect the full stock and compare the task drawing before drawing conclusions from a high score.

## Reproducibility checks

Run the unit suite from the repository root with the dependencies in `requirements.txt`.

```shell
python -m unittest discover -s tests -p test_replay.py -v
```

The tests build small reference sets in a temporary directory. They exercise stock transfer, recutting, tool shape, clearance, rejection gates and work bounds. A numerical check compares analytical segment hits for cylinders, cones and hemispheres with densely sampled translations away from tangencies. The first run may take longer while Numba compiles the kernels.

A separate development check used two simulated strategies per task, one partial submission and at least one deliberate rejection. The second reference set changed the sampling seed and doubled the number of uniform stock and surface samples. These are geometry controls constructed for the evaluator. They are independent of agent performance.

| Task and strategy | Standard | Denser |
|---|---:|---:|
| CAM-001 · full-width slots and longitudinal rear passes | 99.9341 | 99.9308 |
| CAM-001 · offset slot contours and transverse rear passes | 100.0000 | 100.0000 |
| CAM-001 · slots only | 66.9686 | 66.9597 |
| CAM-013 · full-diameter counterbores | 100.0000 | 100.0000 |
| CAM-013 · pilot holes and interpolated counterbores | 100.0000 | 100.0000 |
| CAM-013 · front only | 52.9412 | 52.9417 |
| CAM-050 · lid recess before cavity | 99.8344 | 99.8095 |
| CAM-050 · smaller transverse cutter and cavity first | 99.8439 | 99.8166 |
| CAM-050 · top only | 77.6163 | 77.6358 |

Both sample sets rejected a displaced slot, a rapid into fresh stock and two overdepth controls. The largest observed change for a positive control was 0.0273 points. This small study covers three tasks. Thresholds can amplify sampling differences near the completion boundary on other paths.

## Maintainer notes

Call `evaluator.replay.evaluate(task_id, tools, moves, reference_dir)` only with validated motion and a trusted reference directory. The evaluator reads one `CAM-NNN.npz` without pickle, containing `points[N,3]`, `stock[2,3]` (min and max corners), integer `role[N]`, zero-based integer `region[N]` and optional `axes[K,3]` and `names[R]`. The private references belong outside the public repository. Job state is local to each evaluation.

In addition to the submission limits, each task can index at most 1,000,000 stock samples and 12,000,000 sample–orientation pairs. The deterministic work allowance is 1,200,000,000 units per task. Each visited rectangular grid range costs four units per candidate cell, plus one per sample in a cell that passes spatial pruning. Very long diagonal moves, large holders and dense low-clearance paths may exhaust the allowance. The service also applies independent resource limits.
