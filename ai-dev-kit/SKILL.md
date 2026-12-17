---
name: sunward-boulevard
description: 在向阳大道 UrhoX 工程中运行和调整电影运镜、自由漫游、场景与车辆材质，定位启动问题并用实机截图验证。
---

# 向阳大道 · AI 说明书

在包含 [项目配置](../.project/project.json) 和 [Play.cmd](../Play.cmd) 的工程根目录工作。项目 ID 为 `urhox-official-sunward-boulevard`。先读与任务有关的文件，避免在旧移植工程或其他工作目录中修改同名场景。

## 运行与验收

Windows 需要 Python 3.11+ 和已安装的 UrhoX Editor。用 PowerShell 在项目根目录执行。启动器会选择最新可用的配套 Runtime。非标准安装位置可用 `URHOX_EDITOR_HOME` 指向含 `installation.json` 和 `versions` 的安装根目录。

| 目标 | 命令或操作 | 预期画面 |
|---|---|---|
| 双击看电影 | 双击 `Play.cmd` 或运行 `.\Play.cmd -demo` | 从红白餐厅街角开始自动运镜，播完一次回到漫游 |
| 直接漫游 | `.\Play.cmd -free` 或编辑器无参数 Play | 从棕榈大道起步，可使用 WASD 和鼠标 |
| 脚本启动 | `python -B production/runtime.py play -demo` | 与双击入口相同。去掉 `-demo` 则自由漫游 |
| 取启动画面 | `python -B production/runtime.py preview -demo --size 1280 720 --frames 68` | 到指定渲染帧后退出并写入 `.cache/preview.png` |

电影共 13 镜、1,043 帧，按 24 fps 播放约 43.46 秒。F7 从头播放电影，F8 回放漫游路线。K 暂停或继续，J 和 L 跳到上一处或下一处留帧，左右键逐帧查看。Esc 或移动键可中途接管，R 回到起点。首次准备资源或编译 Shader 会增加等待时间。

检查启动行为时，区分进程存在、窗口可见和镜头确实在移动。看 `.cache/logs/` 中的 `SUNWARD startup film` 或 `SUNWARD startup play`，再核对实机画面。渲染帧号由设备性能决定，不能当作电影时间轴帧号。[电影开场](../deliverables/Demo_Start.jpg)与[漫游起点](../deliverables/Start.jpg)可用于辨认模式。

## 修改位置

- **启动模式**　[Play.cmd](../Play.cmd) 默认附加 `-demo`。[runtime.py](../production/runtime.py) 解析参数并选择资源目录。[main.lua](../scripts/LuaScripts/main.lua) 读取 Runtime 参数，自动播放和 F7 共用 `startTrack("film")`。Windows 交互启动需要可见窗口，勿给它加隐藏窗口的 `-tool_mode`。录制和检查继续走工具模式。
- **镜头与景深**　[Lenses.lua](../scripts/LuaScripts/Lenses.lua) 保存电影、漫游和固定机位。[Playback.lua](../scripts/LuaScripts/Playback.lua) 控制播放、跳镜和暂停，[Stage.lua](../scripts/LuaScripts/Stage.lua) 负责相机、景深和切镜边界。时间轴从 0 计数，Lua 数组从 1 计数。改焦距或切镜时同步核对 [takes.json](../production/takes.json)、书签与 [录制工具](../production/README.md) 的留帧。
- **场景、光照与碰撞**　入口为 [Sunward.xml](../assets/Scenes/Sunward.xml)。灯光、雾和调色优先在资源中调整。场景使用米制、Y 轴向上。[Walk.lua](../scripts/LuaScripts/Walk.lua) 处理碰撞与玩家控制。资源和同名 `.meta` 保持配对，场景 UUID 变化时同步 [LocalBindings.lua](../scripts/LuaScripts/LocalBindings.lua) 的本地映射。
- **街车**　车位、材质、三档模型和反射采集见 [车辆制作说明](../production/coachwork.md)。车位环境图来自固定街景，移动汽车或大改布景后按需重拍。F7 的 13 镜电影与单独录制的 10 镜车辆短片是两条不同的轨道。

## 按改动选择检查

启动参数改动直接验证双击、`-free`、Esc 接管与播放结束。涉及场景引用时运行 `python -B production/verify.py`。改动碰撞或时间轴时运行 `python -B production/runtime.py verify --script _proc/audit.lua --size 960 540`，检查 `SUNWARD AUDIT PASS` 并查看相关实机画面。

录制任务共用 `.cache/camera.job`，同一工程按批次串行录制。进程记录位于 `.cache/runtime.jsonl`，专用采集工具可能写入其任务子目录。只结束核对过 PID、启动时间和工程路径的自启进程。

更改正式文件后同步 [SHA256SUMS.txt](../SHA256SUMS.txt)，清单不包含自身。正式静帧和画廊放在 `deliverables/`。MP4 保留在本地 `deliverables/editions/`，不上传视频、缓存或临时帧序列。正常播放电影无需 MP4。
