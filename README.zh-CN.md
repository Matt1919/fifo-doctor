# FIFO Doctor · 同步 FIFO 调试台

[中文波形演示](https://matt1919.github.io/fifo-doctor/?case=repair&lang=zh) · [下载 V1](https://github.com/Matt1919/fifo-doctor/releases/download/v1.0.0/fifo-doctor-1.0.0.zip) · [测试记录和代码来源](BENCHMARK.md) · [English](README.md)

把写好的同步 FIFO 模块交给本地调试台，确认端口、容量和读写时序，它会生成测试、调用仿真器，找出第一处和预期不符的行为。你可以让它尝试修改一处表达式，也可以只看诊断结果。

## 看一次修复

[示例代码](cases/skip.v)里，第一次读数正确，第二次却跳过了一个数据。点击下图，切换到「修复后」，光标会停在同一拍，方便对照原始输出 `0xB5` 和正确的 `0x98`。

[![第 29 拍读数错误与读指针补丁](docs/preview.png)](https://matt1919.github.io/fifo-doctor/?case=repair&lang=zh)

```diff
- rptr <= rptr + 2;
+ rptr <= rptr + 1;
```

这是人为加入的错误。模型前两次重复了已有表达式，第三次把读指针步长从 2 改回 1。同一组 781 拍中，读错的拍数从 **133 降到了 0**。换一套输入再跑 674 拍，也没有偏差。快速规则同样能修好这个例子。

再看[这份外部设计](https://matt1919.github.io/fifo-doctor/?case=blocked&lang=zh)。719 拍仿真全部通过，但综合工具发现多驱动，优化后逻辑单元数为零。调试台保留了日志，没有输出已验收代码。

## 怎么用

**只看演示**　网页可以切换 7 份真实运行记录、逐拍看信号、下载重放包。解压项目后直接打开 `docs/index.html` 也能离线查看。网页不接收你的源码。

**自己跑仿真**　安装 Python 3.11 及以上版本和 Icarus Verilog，把 `iverilog` 和 `vvp` 加入 PATH。在项目目录执行 `python verify_examples.py --replay` 即可重放示例，无需下载模型。

**上传自己的模块**　在 Windows x64 解压项目。安装 Python 和新版 [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases)，在能找到 `iverilog`、`vvp`、`yosys` 及 `verilator_bin` 或 `verilator` 的终端进入项目目录。如果分开安装，也可将 `PHASE_TOOLS` 指向包含 `iv/mingw64/bin` 和 `oss-cad-suite/bin` 的文件夹。

```powershell
python -m pip install -r requirements.txt
python start.py --check
python start.py
```

最后一条命令会打开本机调试页。依赖装好后也能双击 `Start FIFO Doctor.cmd` 启动。保持终端打开，按 Ctrl+C 停止服务。

1. 先加载 `cases/skip.v` 或选择自己的文件。核对时钟、复位电平和读写端口，填写**实际可用容量**。有些设计会留一个空位，存储器深度不一定等于可用容量。
2. 确认读请求成功后才更新输出，还是队首数据始终可见。队列已满时，是否允许同一拍读出旧数据并写入新数据，也要与设计约定一致。
3. 选择「仅检查」「快速规则修复」或「本地 7B + 规则兜底」，点击「开始调试」。查看第一处偏差、候选补丁和验收记录。
4. 下载交付包，打开 `report.html` 查看离线报告。验收通过才有 `verified.sv`，实际改过代码才有 `changes.diff`。原文件保持不变。

[本地调试台截图](evidence/workbench.png) · [单独下载读指针案例](docs/runs/repair.zip)

### 可选的本地模型

```powershell
python setup_runtime.py
python start.py --check
python start.py
```

脚本会下载约 4.68 GB 的 Qwen2.5-7B-Instruct Q4_K_M 权重和 Windows x64 版 llama.cpp CPU 运行文件，核对 SHA-256 后放到 `runtime/`。已有相同文件时可用 `FIFO_RUNTIME` 指向同时包含模型分片和 `cpu/llama-server.exe` 的目录。看到 `Qwen 7B ready` 代表已找到运行文件。若推理不可用，自动模式会回到规则，实际采用哪种补丁以运行记录为准。

## 能力边界

Python 生成边界、绕回、并发和不同读写速率的测试。模型可以补充激励、请求一次额外检查、从候选位置中挑选一处并生成表达式，最多尝试三次。Icarus 负责仿真，Verilator 做静态检查，Yosys 做综合。通过后再换一套输入和参考队列复验。

适用于单个 UTF-8 文件、单模块、单上升沿时钟、高有效读写使能、有满空标志的 FIFO。文件上限 65,000 字节，位宽 1–64 位，可用容量 2–256 项。不处理跨时钟 FIFO、多文件工程或用户测试平台。仿真通过的结论限于所选接口约定和这批测试。多处联动修改、时序收敛和形式验证仍需工程师处理。

只运行可信源码。工具会调用本机 EDA 程序，输入过滤不能代替进程隔离。请保留回环地址，勿将本地服务直接暴露到公网。`sessions/` 和交付包可能包含源码、提示词及运行日志，分享前先检查。

本项目采用 [MIT 许可](LICENSE)。[外部样例](fixtures)保留各自的原始许可和作者信息。模型、运行库与 EDA 软件分别遵循原项目条款。
