# What V1 reproduced

[Back to the project](README.md) · [中文说明](README.zh-CN.md) · [Interactive traces](https://matt1919.github.io/fifo-doctor/)

A mismatch counts **one clock cycle** with an incorrect flag or checked read value. One bad pointer can affect many subsequent reads. The table counts neither independent bugs nor successful repairs per cycle. Cycle numbers start at zero.

## Seven recorded runs

Each link opens the first observed discrepancy or a useful point on a clean trace. Each ZIP includes the original source, a self-contained HTML report, machine-readable results, stimulus, testbench, simulator trace and logs. Only accepted designs include `verified.sv`.

| Trace | Input | Original mismatches | Outcome | Archive |
| --- | --- | ---: | --- | --- |
| [Skipped word](https://matt1919.github.io/fifo-doctor/?case=repair) | Injected, local | 133 / 781 | Qwen proposal 3. Retest 0 / 781, independent 0 / 674 | [ZIP](docs/runs/repair.zip) |
| [Inverted output](https://matt1919.github.io/fifo-doctor/?case=readback) | Injected into a copy of #1 | 161 / 781 | Qwen proposal 1. Retest 0 / 781, independent 0 / 674 | [ZIP](docs/runs/readback.zip) |
| [Uneven traffic](https://matt1919.github.io/fifo-doctor/?case=periodic) | Local, depth 10 | 0 / 886 | Unchanged, independent 0 / 716 | [ZIP](docs/runs/periodic.zip) |
| [Stale empty](https://matt1919.github.io/fifo-doctor/?case=diagnosis) | #2 | 231 / 781 | No accepted patch | [ZIP](docs/runs/diagnosis.zip) |
| [Write priority](https://matt1919.github.io/fifo-doctor/?case=priority) | #7 | 248 / 1,277 | Check the simultaneous transfer contract | [ZIP](docs/runs/priority.zip) |
| [Unknown read](https://matt1919.github.io/fifo-doctor/?case=wrap) | #8 | 59 / 781 | Suspected address wrap, unresolved | [ZIP](docs/runs/wrap.zip) |
| [Synthesis rejected](https://matt1919.github.io/fifo-doctor/?case=blocked) | #6 | 0 / 719 | Conflicting drivers and zero cells | [ZIP](docs/runs/blocked.zip) |

These are selected demonstrations. Both repairs use injected faults. The first-word case informed [how V1 ranks assignments](firstword.py). Neither repair establishes a success rate on unseen RTL. Cases #7 and #8 were separate [spot checks](evidence/spot-check.json). V1 localized the first divergence on both and delivered a repair on neither.

## Eight unmodified designs

All files are pinned to the upstream revision linked below. Local copies include the source, Git blob identifiers and upstream license in [fixtures](fixtures). The [recorded settings and measurements](evidence/external.json) include port mappings, depth, read timing, stimulus plans and tool outcomes.

| ID | Upstream module | Slots × bits | Mismatches | Observed result |
| ---: | --- | ---: | ---: | --- |
| 1 | [barath-krishnamurthi-s/synchronous-fifo-rtl-to-gds](https://github.com/barath-krishnamurthi-s/synchronous-fifo-rtl-to-gds/blob/10f97149a3105e13187c9971da6e00ad46fe9418/rtl/synchronous_fifo.v) | 8 × 8 | 0 / 781 | Passed, 674 more cycles clean |
| 2 | [yash-jangra/8bit_synchronous_fifo_design](https://github.com/yash-jangra/8bit_synchronous_fifo_design/blob/bc5c95e61c5d3caf93390679134c263313ab6a89/sync_fifo.v) | 8 × 16 | 231 / 781 | Empty still asserted at #7 |
| 3 | [kranthiuppada/synchronous-fifo](https://github.com/kranthiuppada/synchronous-fifo/blob/d216dd0ed92c5d92d0be2ede73a7ed492fcb810c/sync_fifo.v) | 8 × 16 | 0 / 781 | Passed, 674 more cycles clean |
| 4 | [mohnish-27/RTL-to-GDS-Synchronous-FIFO-ASIC](https://github.com/mohnish-27/RTL-to-GDS-Synchronous-FIFO-ASIC/blob/88319d51529adafdb46b92fa2f1f21d59d89f207/rtl/fifo_sync.v) | 8 × 8 | 0 / 781 | Passed, 674 more cycles clean |
| 5 | [diwakar-manikandan/fifo_verification](https://github.com/diwakar-manikandan/fifo_verification/blob/efa231416220196074958a2bfbcbed1fac627c6d/fifo.v) | 8 × 8 | 160 / 781 | Empty still asserted at #7 |
| 6 | [Rahul3056/-Synchronous-FIFO-Design-and-Simulation](https://github.com/Rahul3056/-Synchronous-FIFO-Design-and-Simulation/blob/a3a6bcf28d08e1cb7cc57fb3e0fb5d22702675ad/fifo.v) | 7 × 8 | 0 / 719 | Blocked by synthesis checks |
| 7 | [abhishekabsam/Synchronous-FIFO](https://github.com/abhishekabsam/Synchronous-FIFO/blob/fd8c15c3f658785489e9e164487c50f458f8261b/code_fifo.v) | 16 × 8 | 248 / 1,277 | Data at #97, arbitration differs |
| 8 | [sailajathappeta2011/synchronous-FIFO](https://github.com/sailajathappeta2011/synchronous-FIFO/blob/56bce0dcff037f0c5371d465a8a12b7032e69e01/synchronous%20FIFO/sync_fifo.v) | 8 × 8 | 59 / 781 | Unknown output at #58 |

Three originals passed unchanged, four disagreed with the configured reference queue and one failed the synthesis checks despite matching every simulated cycle. The purpose of this run is to reproduce behavior under specified contracts. A disagreement alone is insufficient evidence of an upstream defect.

All eight contracts use registered reads. Only #4 allows a write when reading from a full queue. On an empty queue, simultaneous requests accept the write only. With room and data available the reference accepts both, which matters for #7. Check that policy with the designer before changing arbitration.

## How a proposal is accepted

1. [Generate stimuli](simulation.py) for reset, overflow, underflow, wraparound, simultaneous access and unequal producer/consumer rates. Model-assisted runs can add actions. Lengths therefore vary with the capacity and plan.
2. Compare the trace with a software queue. The model can request a wrap, full or lint check and propose a restricted expression at a ranked assignment. Keep rejected attempts. A rule-based fallback can also produce a patch.
3. Run the candidate against the same accumulated stimulus. Require successful lint and synthesis, nonzero cell count, no flagged driver conflicts or loops, and no new width warnings for an edit.
4. Freeze the candidate. Replay and run a second stimulus suite with another reference implementation (ring buffer) and seed (130873 vs 713). Its results cannot guide a retry. These are two checks of the same contract. Neither is a formal proof.

[Local regression](evidence/acceptance.json) uses nine development cases in fast mode. Four passed unchanged, four were repaired by rules, and one was left as a diagnosis. For the skipped word, fast mode uses 762 cycles and the archived model run uses 781. Do not compare raw failure counts across different inputs as a measure of model quality.

## Reproduce

Run from the extracted project with Python 3.11+ and assertions enabled. The first command is standard-library only. The second needs Icarus. The last two use the [local setup](README.md#local-workbench).

```shell
python verify_examples.py
python verify_examples.py --replay
python verify_examples.py --external
python check_local.py
```

- The first command checks [V1 file hashes](evidence/product-lock.json), fixture blobs, all seven ZIPs, the viewer data and expected delivery files.
- `--replay` recompiles each recorded testbench and DUT, compares the output data and flags cycle by cycle, and checks the [expected exit outcomes](evidence/replay-checks.json). A faithfully reproduced failing input is a successful replay.
- `--external` resimulates untouched modules and repeats the lint/synthesis gate. It uses saved plans. Neither replay nor the external check reruns model inference.
- `check_local.py` runs the nine fast-mode regression cases. To try a fresh model proposal use the workbench with `cases/skip.v` and automatic mode. Results can vary by runtime.
- `python verify_examples.py --export` rebuilds `docs/trace-data.js` from the recorded ZIPs.

Full workbench tested on Windows x64 with Python 3.13, Icarus Verilog 13, Verilator 5.055 development build and Yosys 0.72+113. The quality checks parse tool output. Older Yosys statistics formats and Verilator versions lacking `WIDTHEXPAND` or `WIDTHTRUNC` can change the result. The CI workflow checks the archives and runs the Icarus replay only.

## Replay one run

Extract [repair.zip](docs/runs/repair.zip) into a new directory. Open `report.html` offline or run the following there with Icarus on PATH.

```shell
python replay.py
```

```text
before matches archived waveform FAIL 781
submitted matches archived waveform PASS 781
independent matches archived waveform PASS 674
```

The bundle script exits 0 for a reproduced accepted design, 1 for a reproduced diagnosis or withheld design, and 2 for a changed waveform or simulation outcome. Use the repository wrapper above to check all seven outcomes together.
