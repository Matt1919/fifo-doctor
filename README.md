# FIFO Doctor

[Open the trace viewer](https://matt1919.github.io/fifo-doctor/) · [Download V1](https://github.com/Matt1919/fifo-doctor/releases/tag/v1.0.0) · [Tests and sources](BENCHMARK.md) · [中文](README.zh-CN.md)

A local debugger for small, single-clock Verilog FIFOs. Give it a module, confirm how reads and writes should behave, and inspect the first cycle that disagrees with a reference queue. It can try a one-expression repair and run the edited design through simulation, lint and synthesis.

**Try cycle 29.** In [skip.v](cases/skip.v) the first read is correct. The second returns `0xB5` when the queue still owes us `0x98`. Open the screenshot and switch from **Original** to **Patched**. The cursor stays on that read.

[![Cycle 29 in the recorded FIFO simulation, before the read pointer fix](docs/preview.png)](https://matt1919.github.io/fifo-doctor/?case=repair)

```diff
- rptr <= rptr + 2;
+ rptr <= rptr + 1;
```

This was an injected fault. Qwen's first two proposals repeated existing expressions. The third fixed the stride. Mismatches fell from **133 to 0 across the same 781 cycles**, with zero mismatches on a separate 674-cycle run. A built-in rule can also fix this example. [Download the trace, testbench and patch](docs/runs/repair.zip).

For a harder case, [inspect a design that passed all 719 simulated cycles](https://matt1919.github.io/fifo-doctor/?case=blocked). Yosys reported conflicting drivers and the optimized circuit had zero cells. FIFO Doctor withheld the RTL.

## Run it

| Goal | What you need |
| --- | --- |
| Explore seven recorded runs | Open the [viewer](https://matt1919.github.io/fifo-doctor/) or `docs/index.html` offline. It reads saved waveforms. |
| Replay them on your machine | Python 3.11+ and Icarus Verilog on PATH. Run `python verify_examples.py --replay`. |
| Check your own RTL | The local workbench below. The V1 interface and HTML reports are in Chinese. |
| Let Qwen propose edits | Add the optional Windows x64 CPU runtime below. Rules and check-only mode work without weights. |

### Local workbench

Download and extract the [V1 ZIP](https://github.com/Matt1919/fifo-doctor/releases/download/v1.0.0/fifo-doctor-1.0.0.zip) into a writable folder. On Windows x64, install Python 3.11+ and the HDL tools. A recent [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases) provides the tools. Run from a terminal where `iverilog`, `vvp`, `yosys` and `verilator_bin` or `verilator` are on PATH. Use the folder containing `start.py`.

```powershell
python -m pip install -r requirements.txt
python start.py --check
python start.py
```

The last command opens a `127.0.0.1` tab. Keep the terminal open. Once dependencies are set up, `Start FIFO Doctor.cmd` also works. If you have separate Windows tool distributions, set `PHASE_TOOLS` to a folder containing `iv/mingw64/bin` and `oss-cad-suite/bin` before starting. See [tested versions](BENCHMARK.md).

1. Load `cases/skip.v` or select a trusted `.v` or `.sv` file. Confirm clock, reset polarity, pins, **usable** depth, output timing and simultaneous transfers at full.
2. Select **仅检查** (check only), **快速规则修复** (rules) or **本地 7B + 规则兜底** (local model with rule fallback). Click **开始调试**.
3. Inspect the first mismatch and proposed edits. Download the report ZIP. On success it includes `verified.sv`, and if edited, `changes.diff`. The original file stays untouched. Stop the server with Ctrl+C.

[See the local workbench](evidence/workbench.png) · [Replay a bundle](BENCHMARK.md#replay-one-run)

### Optional model

```powershell
python setup_runtime.py
python start.py --check
python start.py
```

This downloads the pinned [Qwen2.5-7B-Instruct Q4_K_M](evidence/Qwen2.5-7B-Instruct.json) weights (~4.68 GB) and a [llama.cpp CPU build](evidence/cpu.json) into `runtime/` and checks their SHA-256 hashes. Allow extra RAM for inference. Existing installations can set `FIFO_RUNTIME` to the folder containing the model shards and `cpu/llama-server.exe`. Check for `Qwen 7B ready` and inspect the proposal origin in the run log. If inference is unavailable, automatic mode falls back to rules.

## What the agent can change

[Python](engine.py) generates reset, boundary, wrap and traffic tests. [Qwen](agent.py) can add a short stimulus sequence, request an extra check and suggest an expression at a ranked assignment site. It sees rejection feedback and has at most three proposal attempts. The testbench, reference queue, interface and acceptance criteria stay fixed.

Icarus runs the testbench. Verilator checks lint and width warnings. Yosys checks synthesis. A candidate must pass a separate sequence before export. The [external checks](BENCHMARK.md#eight-unmodified-designs) include an arbitration mismatch and an unknown read that V1 could not resolve.

**Scope.** One self-contained UTF-8 module up to 65,000 bytes, one rising-edge clock, active-high enables, full/empty outputs, 1–64-bit data and 2–256 usable entries. Registered reads and show-ahead reads are supported. No dual-clock FIFO, multi-file project or supplied testbench. Passing these tests gives simulation evidence for the selected contract. Timing, CDC and formal equivalence require separate checks.

**Local use.** Use trusted RTL only. Input checks do not isolate native EDA tools. Keep the server on loopback. Session folders and exported ZIPs can include source, prompts and tool logs. Review them before sharing. The Pages viewer has no upload endpoint.

## License

[MIT](LICENSE) for this project. Third-party RTL retains its original notices and licenses under [fixtures](fixtures). The model, inference binaries and EDA tools are separate downloads under their own terms.
