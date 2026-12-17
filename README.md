# Sunward Boulevard · 向阳大道

An explorable coastal district built in UrhoX. Walk beneath the palms, look into the shop windows, or play the 13-shot cinematic tour.

![向阳大道，深红色 SF90 停在披萨店前，后面是钴蓝色 918](deliverables/stills/10_Solano.jpg)

从街角的红白餐厅出发，沿棕榈大道走到金色钟楼。坐到露台的餐桌旁，可以看到杯口的热气和斑驳树影。走近披萨店，玻璃门上映着身后的桌椅，门内的炉火依然可见。

[车辆特写](deliverables/Review.html#cars) · [电影开场](deliverables/Demo_Start.jpg) · [漫游起点](deliverables/Start.jpg) · [全尺寸剧照](deliverables/stills/) · [七个固定机位](deliverables/shots/)

街区的七个车位停放着 SF90、918、G63 和敞篷 Ferrari。按 F7 回放，按 K 暂停，再用 L 跳到第 10、11 镜，近看深红清漆上的树影和前灯光导。车窗倒影随视角变化，车身映出的路面和橱窗来自各个车位的实景采集。[材质、车位及复拍说明](production/coachwork.md)

## 快速开始

**双击 [Play.cmd](Play.cmd) 即可自动播放电影运镜。** 从红白餐厅开始，13 个镜头约 43 秒。播放一遍后进入自由漫游，按 Esc 或 WASD 可提前接管。

用 Git 下载完整工程。四款车的模型、材质、贴图和镜头轨道均已包含在内。影片在场景中实时回放，运行时无需下载视频。

```sh
git clone https://github.com/taptap/urhox-official-sunward-boulevard.git
cd urhox-official-sunward-boulevard
```

**在 UrhoX Editor 中**打开包含 [`.project/project.json`](.project/project.json) 的项目根目录，载入 [Sunward.xml](assets/Scenes/Sunward.xml)，点击 Play。无参数时从自由漫游开始，按 F7 播放电影。预览中的门窗会在运行后获得动态街景倒影。

**在 Windows 上直接运行**需要安装 UrhoX Editor 和 Python 3.11 或更新版本。首次启动会在本地准备配套的 Runtime 和着色器缓存。若启动器无法自动找到编辑器，请将环境变量 `URHOX_EDITOR_HOME` 指向包含 `installation.json` 和 `versions` 的安装目录。

在 PowerShell 中也可以手动选择启动模式。

```powershell
.\Play.cmd -demo    # 自动播放电影，与双击相同
.\Play.cmd -free    # 直接进入自由漫游
```

**只看画面**可在下载后用浏览器打开 [本地画廊](deliverables/Review.html)，浏览 13 张 4K 剧照、10 张车辆特写、3 张漫游留帧和 7 个固定机位。按 F7 或 F8 可在运行中的场景里观看完整镜头运动。

## 街区漫游

| 按键 | 操作 |
|---|---|
| WASD、鼠标 | 移动、环视 |
| Shift、C、空格 | 奔跑、蹲下、跳跃 |
| 0 至 6 | 鸟瞰、餐厅街口、转角、大道、斑马线、钟楼和橱窗 |
| F7 / F8 | 在三维场景里回放电影镜头或漫游路线 |
| K、J / L、← / → | 暂停或继续、上一处或下一处留帧、逐帧查看 |
| F9 | 切换完整与轻量街景，调整阴影、雾和部分物件的显示距离 |
| R、Esc | 返回起点、退出回放或释放鼠标 |

| [露台咖啡](deliverables/stills/04_House_Blend.jpg) | [珠宝橱窗](deliverables/stills/09_Rococo.jpg) | [棕榈大道](deliverables/stills/13_Palms.jpg) |
|---|---|---|
| ![咖啡拉花与树影](deliverables/thumbs/04_House_Blend.jpg) | ![红宝石与绒面展托](deliverables/thumbs/09_Rococo.jpg) | ![棕榈树与远处的斜拉桥](deliverables/thumbs/13_Palms.jpg) |

## 场景与制作

- 场景引用 300 个模型，共 4,204 个静态实例。项目资源含 437 个材质、122 张贴图和 27 个表面着色器。街面自动使用按眼高区分的可见性表。
- 榕树、棕榈、灌木与外墙空调共 12 个模型使用四档细节。近景保留原始三角面，远景由引擎选择简化网格。[资产优化与复现](production/efficiency.md)
- 三处临街橱窗使用[透明玻璃材质](assets/Materials/Sunward/plateGlass.xml)，保留玻璃底色、透光和掠射高光。场景只使用主相机，橱窗没有额外的平面反射视口。
- [电影镜头](scripts/LuaScripts/Lenses.lua)与第一人称漫游共用同一座街区。4K 剧照采用多次光圈采样，实时回放使用视口景深，运动边缘和虚化会有细微差别。
- 场景以街面和橱窗观察为主。车辆停放在路边，店内布景为临街视角制作。

[AI 说明书](ai-dev-kit/SKILL.md) · [启动时的实机画面](deliverables/Demo_Start.jpg) · [制作、验证与重新录制](production/README.md) · [文件校验清单](SHA256SUMS.txt)
