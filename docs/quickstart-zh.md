# VISTA Lab 中文快速上手

## 直接演示，无需安装

下载并解压项目，双击 [examples/VISTA-Lab-Replay.html](../examples/VISTA-Lab-Replay.html)。在 GitHub 浏览文件时，请先下载到电脑，再用浏览器打开。这个文件自带合成图像、轨迹、曲线与独立生成的五指样例，无需摄像头、网络或显卡。受管理的浏览器可能限制本地 HTML 文件，此时可以使用下方的本机工作台。

先看 [9 页英文研究计划](../output/pdf/VISTA-Lab-Research-Plan.pdf)。完整学术资料在 [31 页英文合订本](../output/pdf/VISTA-Lab-Research-Collection.pdf) 中。用 macOS「预览」打开目录侧栏，即可跳转不同章节。答辩前可阅读 [90 秒英文演示提纲和五个技术问答](../output/pdf/VISTA-Lab-Demonstration.pdf)。

## 在 Mac 上安装

[英文安装与运行指南 PDF](../output/pdf/VISTA-Lab-Installation-and-Run-Guide.pdf) 现为 4.6.0 版，共 16 页。首次安装从第 3 页开始，离线安装看第 13 页，重启与常见故障看第 14 页，研究模式与设备自检看第 15 至 16 页。

建议使用 Python 3.11。打开「终端」，输入 `python3.11 --version` 检查。如果提示找不到命令，请先从 [Python 官方下载页](https://www.python.org/downloads/macos/) 安装适合你的版本。不要修改 macOS 系统自带的 Python。

已有源码 ZIP 时，解压后在终端输入 `cd` 和一个空格，把包含 `pyproject.toml` 的文件夹拖入终端，按回车。如果从 GitHub 克隆，执行下面两行即可进入目录。

```sh
git clone https://github.com/Daniel-Chen-The-Creator/vista-lab.git
cd vista-lab
```

第一次安装通常需要联网。完全离线安装可参阅[依赖预下载说明](reproduction.md)。

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pip check
python -m vista_lab ui
```

浏览器应自动打开。也可手动打开终端显示的 `http://127.0.0.1:8765`。这是电脑本机地址。按 Control-C 停止服务。若端口已占用，执行 `python -m vista_lab ui --port 8766`。以后只需进入同一项目目录，执行下面两行。

```sh
source .venv/bin/activate
python -m vista_lab ui
```

## 4.6.0 离线包和本机自检

[原生 Mac 测试](https://github.com/Daniel-Chen-The-Creator/vista-lab/actions/runs/52134406755)在 macOS 26.7.3 和 arm64 上通过了 173 项应用测试及 11 项浏览器测试。Intel 版完成了包校验，尚未在 Intel Mac 上运行。

离线包适用于 macOS 13 及以上和 CPython 3.11，需要先安装 Python。原生 Apple 芯片用 arm64 包，Intel 用 x86_64 包。终端执行 `python3.11 -c "import platform; print(platform.machine())"` 可检查当前 Python 的架构。

解压对应的离线包，保留同级的 `vista-lab` 和 `vista-wheels` 两个目录。从终端进入 `vista-lab` 后逐行执行以下命令。校验应显示 23 个包通过。失败时请先检查架构和文件完整性。

```sh
python3.11 scripts/verify_mac_cache.py
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --no-index -f ../vista-wheels -r requirements.txt
python -m pip install --no-index -f ../vista-wheels -e .
python -m pip check
python scripts/check_platform.py --output results/check.json
python -m vista_lab ui
```

自检会运行五个模式并检查 PDF、CSV 和本地网页。再次运行时更换输出文件名，已有记录会保留。默认跳过摄像头。要主动验证一帧读取和设备释放，先关闭占用摄像头的应用，停止工作台，再运行 `python scripts/check_platform.py --camera-index 0 --output results/camera-check.json`。按实际设备修改编号，仅在打算使用该相机时授权。程序只在内存读取一帧。

## 90 秒演示路线

下表中的帧号从 0 开始，默认实验为 **Occlusion and turn · Seed 42**。

| 动作 | 可以观察到的现象 |
| --- | --- |
| 在 **Live / Replay** 暂停，拖到第 74 帧 | 小球被遮挡，橙色原始检测点消失。Kalman 状态为 Predicted，表示只有预测。 |
| 逐帧前进到第 78 帧 | 首次重新捕获，状态为 Reacquired。 |
| 在 **Estimate** 切换 Raw、EMA 和 Kalman | 显示对应的估计轨迹。在 **Prediction** 选择 100、250 或 500 ms。 |
| 进入 **Experiments** | 对比误差、覆盖率和每帧处理时间。三个方法的共同有效帧为 203。点击 **Failure review** 中的条目可定位最大误差片段。 |
| 进入 **Hand simulation** | 切换周期和手指，点击带下划线的 M1 接触时间。手部数据采用独立的周期时钟。 |
| 点击 **View intent** | 返回视觉实验第 99 帧。连续 5 帧有效入区后只产生一次模拟意向。第 136 帧确认离开。 |
| 点击 **PDF** 或 **Export** | 本机工作台可导出英文 PDF 或完整 ZIP。独立 HTML 中的 **CSV** 可下载轨迹表。 |

时间轴拖动只读取已保存的结果。切换回放速度不会改变预测、误差和触发次数。修改参数时请点 **New run** 建立新实验，已有结果仍会保留。

## 复现实验

以下命令在已激活虚拟环境的项目目录中分别执行。完整基准会计算 35 个序列，终端逐个显示进度。可按 Control-C 中止，按[实验协议](experiment-methods.md)中的断点恢复说明继续。

```sh
python -m vista_lab demo --headless --seed 42
python -m vista_lab audit --run-id latest
python -m vista_lab report --run-id latest
python scripts/verify_clean.py
python -m vista_lab benchmark --config configs/benchmark.json
python -m vista_lab association
python -m vista_lab calibrate --synthetic
python -m vista_lab hand-demo --mock
python -m vista_lab validate-events examples/hand-events.jsonl
python -m pytest -q
```

- `results/vista.sqlite3` 保存轨迹、估计、事件、配置和指标。每次实验都有独立编号。
- `results/runs/实验编号/` 中有 `replay.html`、`report.pdf`、`tracks.csv`、`metrics.csv`、`predictions.csv` 和复现配置。带虚拟区的实验还会生成 `hand-events.jsonl`。
- `results/benchmarks/批次编号/` 包含主研究 PDF、逐序列统计、场景汇总和配对差异。`latest` 会随每个新实验更新。
- 基础测试会跳过缺少浏览器工具或外部仿真文件的专用检查。它们的安装、调用方式在[复现说明](reproduction.md)中。

## 自己的视频和摄像头

在 **New run** 中选择 **Local video**，可附加 [CSV 格式](../examples/annotations.csv)的人工标注。标注需匹配你的视频，不能直接套用示例坐标。没有标注时，界面显示 N/A。点击 **Colour and motion thresholds** 调节阈值。默认追踪橙色圆形目标，OpenCV 的色相范围为 0 到 179。

本机网页通过临时文件解码视频，结束后清除该副本，内存仅保留最近两次网页导入各自前 600 帧的预览。网页导入限制为 128 MiB 和 3,600 帧。较长的本地视频使用下列命令，并替换成实际文件路径。

```sh
python -m vista_lab analyze --video "/path/to/clip.mov"
```

只有主动选择 **Camera** 并点击 **Start camera** 才会尝试开启设备。请在 macOS「系统设置 → 隐私与安全性 → 摄像头」检查终端或运行 Python 的应用权限。**Reset track** 清空跟踪历史并保留采集时钟。**Stop camera** 释放设备。实时画面只存在内存，不写入数据库。拒绝授权后仍可继续用合成序列。

## 标定与灵巧手

按实际大小 100% 横向打印 [Letter 标定板](../output/pdf/VISTA-Lab-Calibration-Target.pdf)，用尺核对 50 mm 标尺并固定在平面上。用同一台固定相机拍摄板面，确保四个中心检查标记都可见。下列命令的路径与安装编号需要换成自己的。每次移动相机、调整裁切或改变分辨率都应重新标定。

```sh
python -m vista_lab calibrate --image board-photo.jpg --setup-id desk-01 --out results/desk.json
python -m vista_lab analyze --video clip.mov --calibration results/desk.json --setup-id desk-01
```

软件能检查图像尺寸和安装编号。你需要自行确认支架、角度、焦距、缩放和目标所在平面。超出标定范围会留空毫米坐标。立体小球球心与桌面之间有高度差，平面映射会产生视差，不能用来推断单目深度或真实抓取距离。

内置手部数据标为 `synthetic_fixture`。要练习导入，请在本机工作台的 **Hand simulation** 页面点 **Import ZIP**，选择 [VISTA-Lab-Synthetic-Hand.zip](../examples/VISTA-Lab-Synthetic-Hand.zip)，不用解压。首次导入得到 20 条摘要、3,000 条采样，重复导入会复用同一批次。

手头另有 HandSim 文件时，可通过 **Import ZIP** 或 `python -m vista_lab hand-import --input 文件路径` 导入。只读取两个规定目录中的成对 CSV。M0 为固定闭合，M1 为各手指确认接触后分别停止。ADC 是模拟计数，不能据此判断真实作用力或抓取成功率。

## 汇报前需要本人核验

1. 在自己的 Mac 上完成安装、断网演示和导出，并记录系统与 Python 版本。
2. 亲自复算静止抖动、急转弯滞后与至少一个失败片段。明确区分处理耗时和源时间上的响应滞后。
3. 如需声称真实精度，请另采集获得授权的视频并独立标注，实测标定板和检查点。基础实验使用合成数据。扩展研究另有 VOT2016 视频与 Middlebury 双目图像的独立结果。
4. 按课程规定说明 AI 在代码、文档和测试中的协助。只陈述自己实际完成并能独立说明的工作。V5 仅为未来设计，本轮没有驱动实体硬件。

## 研究模式

安装 4.6.0 后，在工作台点击 **Research modes**。默认访问地址为 `http://127.0.0.1:8765/research`。旧版单文件回放仅用于演示。每次评分独立保存到 `results/research`，详情见[英文操作说明](research-modes.md)。**Study files** 提供历史英文 PDF 和包含数据表的 ZIP。

1. **Video labels** 打开本地视频，暂停后点选目标中心，用 H 标记遮挡，方向键逐帧移动。**Save draft** 保存草稿，**Score labels** 计算误差并导出。可先用 **Use practice labels** 检查流程。
2. **Multi-target** 打开多个同色标记物的视频，选择编号、拖动时间条或点击 **Next interruption**。实线表示测量值，虚线表示预测值。在 **Scoring with labels** 导入含 `target_id` 的 CSV 后点击 **Run again**，即可计算 IDF1 和换号次数。
3. **Sync replay** 把视频、仿真指令和 ADC 读数放在同一条时间轴上。默认将视频第 99 帧映射到仿真周期起点。点击 **Change sources or mapping** 可导入 HandSim ZIP、选择模式与周期，调整时间锚点、速率和误差容限。这里的同步关系由使用者设定，无法测量真实硬件延迟。
4. **Auto-tune** 在开发视频上选参数，再用独立视频对比原配置。选择 **Two local videos** 可导入两段视频及各自的标注 CSV。**Preset JSON** 保存参数，**Apply to a new demo** 和 **Analyze another video** 用该配置创建新实验。覆盖率和误差应一起看。详见[调参实验](../output/pdf/VISTA-Lab-Parameter-Search.pdf)和[跨场景检验](../output/pdf/VISTA-Lab-Transfer-Check.pdf)。
5. **Stereo 3D** 可在 **Moving marker** 查看三维轨迹，在 **Textured planes** 点选稠密深度图。**Use local data** 支持原始或已校正的双目图像、同步视频或对应点 CSV。导入实际标定参数，确认左右次序和分辨率，再点击 **Reconstruct local data**。示例参数只适用于示例。详见[双目操作说明](research-modes.md#5-stereo-3d)。

### 复现实测与使用自己的设备

- 阅读[英文实测报告](../output/pdf/VISTA-Lab-Field-Validation.pdf)和[实验步骤](validation.md)。单目标预设在新录像上的准确率很低。逐帧输出坐标不能保证锁定了正确的目标。
- 两人分别标注同一段视频，避免查看对方草稿和算法结果。用 **Compare second CSV** 导入第二份标注，保存分歧记录后再校对。多目标标注可加 `occluded` 列。时间映射可导入 **Independent event CSV**，检查帧不能与锚点重复。
- [双目标定板](../output/pdf/VISTA-Lab-Stereo-Target.pdf)和单相机平面标定板不同。按原尺寸横向打印，核对 50 mm 标尺，实测方格边长。相机位置、分辨率和焦距保持不变，拍摄位置与倾角各异的至少 10 对图片。将图片命名为 `left01.png`、`right01.png` 等并放入 `board`。运行 `python -m vista_lab depth --calibrate board --square-mm 20 --hold-out 2`，把 20 换成实测毫米数。末两对仅用于检验。
- 打开输出目录中的 `report.pdf`，验证基线和已知距离后，再在 **Load camera JSON** 导入 `rectification.json` 处理原始画面，或导入 `rig.json` 处理已校正画面。可提供 `frame_index,reference_z_mm` 两列的外部测距 CSV，检查运动标记点沿左相机光轴的深度误差。
