# 向阳大道 · 场景与摄影工具

下列命令在项目根目录执行。Windows 启动器使用本地安装的 UrhoX Editor 配套 Runtime。实测环境为 Windows x64、Direct3D 11、UrhoX 0.9.0-beta.79 和 Python 3.12。仓库不分发编辑器或 Runtime。

## 检查与运行

双击根目录的 `Play.cmd` 会自动传入 `-demo`。从命令行运行 `python -B production/runtime.py play -demo` 同样会立即播放 13 镜电影。直接运行 `python -B production/runtime.py play` 或 `.\Play.cmd -free` 进入自由漫游。需要调整镜头时参阅 [AI 说明书](../ai-dev-kit/SKILL.md)。

```powershell
python -B production/runtime.py editor-version
python -B production/verify.py
python -B production/runtime.py verify --script _proc/audit.lua --size 960 540
python -B production/runtime.py preview -demo --size 1280 720 --frames 68
```

第一条命令显示实际选择的 Runtime 路径。静态检查核对项目标识、模型、材质、资源引用及碰撞网格。实机检查覆盖 75 组碰撞、镜头轨道、移动和轻量档切换，成功时输出 `SUNWARD AUDIT PASS`。最后一条命令从电影开场截取 `.cache/preview.png`，去掉 `-demo` 可检查自由漫游起点。

[关卡](../assets/Scenes/Sunward.xml) 内保存灯光、雾、天空、景深和 [Sea Glass 调色表](../assets/Textures/Sunward/SeaGlass.cube) 的引用。[Stage.lua](../scripts/LuaScripts/Stage.lua) 创建主视口并在相机移动后更新街面可见性。三处橱窗使用 [SW_Window.shader](../assets/Shaders/BLGL/SW_Window.shader)，保留透明度、玻璃高光和遮阳篷下的色调。

[sea_light.py](sea_light.py) 负责产生 32³ 调色表并写入场景灯光参数。安装 NumPy 后运行 `python -B production/sea_light.py` 可重新生成。工具会检查 [lighting.json](lighting.json) 或本机最近一次生成时记录的哈希，发现后续手工修改时停止，避免覆盖编辑器中的调整。

## 街车与环境采集

[车辆制作说明](coachwork.md)列出七处车位、四种车型和本地复拍方式。[车辆清单](coachwork.json)记录原位编号、朝向和三档网格。车身和玻璃按场景内的静态资源加载。七张环境图来自实景六面采集，正常游戏不重复拍摄。车身与座舱采用近景几何，碰撞使用各自的低细节网格。

## 街面遮挡和完整画质对照

[街面可见性](efficiency.md) 随关卡自动启用。修改店面墙体、静态模型或太阳方向后，请用 `python -B production/visibility.py` 检查遮挡表。核对变化后加 `--write` 重新生成。此工具使用 NumPy。关卡 XML 的校验值不匹配时自动恢复原始绘制。

`python -B production/compare_visibility.py` 以完整画质在 1080p 对比优化开关，结果和逐帧 CSV 随日志写入 `.cache/logs/`。传入 `--csv 文件路径` 可在不启动引擎的情况下复算。原有 `performance.py` 继续用于比较 F9 两档。

[街道材质工具](street_materials.py) 维护建筑、设备与植物材质分组、贴图复用及常量采样。运行 `python -B production/street_materials.py` 可验证合批可逆性，需要 NumPy 和 Pillow。详见[生成与维护说明](efficiency.md)。

## 太阳光与静态阴影缓存

用 [时序阴影对照工具](sun_shadows.py) 单独测普通 CSM、Temporal CSM 和 Temporal CSM 加静态深度缓存。三组均保留完整画质与街面遮挡。详见[开关与复测方法](efficiency.md)。

## 重新录制

运行和静态检查仅使用 Python 标准库。录制需 NumPy、Pillow、FFmpeg 和 ffprobe，可选 Numba 加速图像累积。准备约 35 GiB 的帧序列空间，另为 Runtime 和输出视频预留空间。

```powershell
python -m pip install numpy pillow
python -B production/render.py closeups film 577 657 --size 1280 720 --warm 24 --samples 4
```

试拍结果位于 `.cache/closeups/`。再次试拍请指定新的批次名称。仓库只分发静态画面和可在引擎中回放的相机轨道。下表列出本地录制预设，视频和自定义录制批次已加入忽略列表。

| 内容 | 分辨率 | 帧率 | 帧数 | 时长 |
|---|---|---|---|---|
| 电影 | 3840 × 2160 | 24 fps | 1,043 | 43.46 秒 |
| 漫游 | 1920 × 1080 | 30 fps | 1,019 | 33.97 秒 |

以下示例使用新批次 `daylight`，成片放在 `deliverables/editions/daylight/`。所有录制进程共用一份相机任务文件，请逐个运行。

```powershell
python -B production/shoot.py film --edition daylight
python -B production/finish.py film --edition daylight
python -B production/shoot.py walk --edition daylight
python -B production/finish.py walk --edition daylight
python -B production/finish.py check --edition daylight
python -B production/render.py survey-daylight views --range 0 7 --size 1920 1080 --warm 50 --png
python -B production/finish.py survey --edition daylight
```

电影的 13 个镜头使用 [takes.json](takes.json) 中的焦距和光圈，帧号从 0 开始。可加 `--until 88` 只录第一个镜头，之后用同一批次续录。若中途更改了资源或摄影输入，请另选批次。运行 `python -B production/performance.py` 可单独测量七个机位和街景轻量档，结果在 `.cache/benchmark.json`。
