# 向阳大道 · 街车与电影镜头

七个原车位换用四款车。保留街区路线、摩托车、自行车和路边摊，车辆仍是静态停放。运行场景后按 F7 回放，J、L 可在镜头间跳转。第 10 镜拍摄披萨店前的 SF90 和蓝色 918，第 11 镜对焦 SF90 前灯组。F8 沿原路线漫游。

## 车辆与取景

| 位置 | 车型 | 漆色 | 场景编号 |
|---|---|---|---|
| 披萨店 | Ferrari SF90 | 深红 | 1451 |
| 红白餐厅 | Porsche 918 | 铂银 | 1453 |
| 餐厅对街 | Ferrari 敞篷 | 珊瑚橙 | 1455 |
| 林荫大道 | Mercedes-AMG G63 | 墨蓝 | 1457 |
| 中央绿带 | Ferrari 敞篷 | 象牙白 | 1459 |
| 鲜果摊侧街 | Mercedes-AMG G63 | 深青绿 | 1461 |
| 珠宝店街口 | Porsche 918 | 钴蓝 | 1463 |

各车身编号加一即为对应的玻璃节点。车模和内饰取自 TapTap 的 city-racing 项目。工程包含处理后的完整车辆资源，可以直接在编辑器中查看和运行。

## 画面取舍

- 车身用金属底色和独立清漆层。细颗粒贴在模型表面，按像素覆盖程度淡出。车轮、拉丝金属、铬件、橡胶与碳纤维按原材质槽区分。
- 每个车位移除车辆后拍摄前后左右上下六个方向，把街景合为一张八面体环境图。按观察方向和表面法线取样，并对近处路面做位置修正。真实太阳、阴影与屏幕空间反射继续生效。环境图记录固定街区，移动车位或更换大范围布景后应重拍，画面外的动态物体不会实时出现在环境图中。
- 车窗与灯罩采用不同透射率，斜视时增加反射。灯内光导和独立外罩分层。明暗过渡同时保留仪表、座椅、轮辐和卡钳。
- 用 112 个方向计算近场遮蔽，存入模型顶点色。车底间接遮蔽单独投在路面，轮胎按四处接地点加深。每辆车有三档几何细节，近处使用完整内饰，远处沿用相应的简化件。实体车身和玻璃的碰撞采用第三级网格。

## 制作与复现

正常游玩直接使用场景和资源，不依赖源车库、离线采集目录或 Python 建模库。原始基准为向阳大道 `5afa7c0`。资源位于 `assets/Models/Coachwork`、`assets/Materials/Coachwork`、`assets/Textures/Coachwork` 和 `assets/Shaders/BLGL/SW_Auto*.shader`。位置、槽位和三角形统计保存在 [coachwork.json](coachwork.json)。

重拍车位环境图和实机画面需要 NumPy 和 Pillow。仅重新导入原始模型时额外需要 Numba，以及包含 `Meshes`、`Prefabs` 和 `Textures` 的源素材目录。若使用 Git LFS，请先确保本地已有二进制实体。下列示例从工程根目录执行，复拍时为每批指定空闲目录名。拍摄程序按需启用独立的离屏视口，不改变游戏设置或引擎源码。

```powershell
python -B production/runtime.py editor-version
python -B production/coachwork_bake.py probes --batch baytest
# 可选，持有源车库的原始资产时才执行下一行
# python -B production/coachwork.py --source "<源素材目录>" --plates .cache/sunward-cars/baytest
python -B production/verify.py
python -B production/runtime.py verify --script _proc/audit.lua --size 960 540
python -B production/coachwork_bake.py street --batch review --width 1920
```

复拍镜头使用 `scripts/_proc/coachwork.lua`。室外展示使用原场景的延迟渲染、天空、日光、阴影和 Sea Glass 调色，无附加摄影棚或离线补光。手动修改资源后先核对差异，重新导入会检查交付清单和本机生成记录。


## 本地成片与验收

[车辆特写画廊](../deliverables/Review.html#cars)收录了短片中的 10 组运镜。MP4 不随仓库分发，可按下方命令在本地录制。示例成片长 20.67 秒。拍摄时间固定为场景午后，镜头移动，汽车不行驶。输出为 1920 × 1080、24 fps、无声 H.264，496 帧共计 2,976 次实机曝光。正常游戏仍使用原 13 镜剪辑，单独的车展短片只在离线录制时载入新轨道。

[技术验收记录](../deliverables/coachwork/validation.json)包含本机版本、场景摘要、三级几何面数、碰撞、镜头和成片解码结果。搭配 UrhoX 0.9.0-beta.79 的 Windows Runtime 运行，75 组碰撞均通过。7 处车位的 14 个原节点和新加入的 7 处车底遮蔽以外，其余 4,183 个静态实例保持原样。画廊保留原有剧照的文件名，便于复用旧链接。

以下命令给镜头首尾拍样张，随后生成 1080p 短片。两步按顺序执行。每批使用一个未占用的名称。新短片和解码记录分别位于该批目录的 `Sunward_Cars.mp4` 和 `reel.json`。正式交付片放入 `deliverables/editions/coachwork/`，不加入 Git。

```powershell
python -B production/coachwork_bake.py boards --batch car-boards --width 1280
python -B production/coachwork_bake.py reel --batch coachwork-release --width 1920 --samples 6
```

在 [本地画廊](../deliverables/Review.html#cars) 的「车辆特写」页签查看各车型和局部。机位截图和片内镜头均来自同一实机场景。若只复制了静帧而未携带视频，画廊会自动隐藏播放按钮。
