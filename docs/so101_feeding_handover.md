# SO-101 喂零食任务：交接文档

> 写于 2026-12-12，macOS 阶段结束、转到 Linux 继续开发时。
> 分支：`so101-feeding`（基于 `main`，fork `jiucai233/rio`）。

## 1. 任务定义

SO-101 从桌上抓起一块零食，送到人嘴前 3–5 cm 处停住；人凑过去用嘴取走，机械臂再回到初始姿态。

- 两个相机：`front` 拍桌面、机械臂和人脸；`wrist` 装在夹爪上。
- 用主臂遥操作采数据 → 转成 LeRobot 格式 → 在 LeRobot 里训练 ACT（以后再试 pi0/pi0.5）→ 回到 RIO 部署。
- **待定：嘴边的夹爪策略。** macOS 上录的练习数据里，"到嘴边张开夹爪"和"一直夹着让人咬下来"两种都出现过。两种不能混着录。建议选"张开"：人不用往外拽，夹爪不容易过载，模型执行时也不会跟人较劲。正式开录前先定下来。

## 2. 这个分支改了什么

| 提交 | 文件 | 内容 |
|---|---|---|
| `fix(data)` | `rio/data/lerobot_formatter.py` | 兼容 LeRobot ≥ 0.4 的导入路径（`lerobot.common` 已被拆掉） |
| `feat(data)` | `examples/data/convert.py` | 新增 `--mapping so101`，输出 LeRobot SO-101 的字段名；转换时把状态和动作里的空值，用同一条 episode 里最近的有效值补上 |
| `fix(teleop)` | `examples/teleop_leader_follower.py` | 控制循环卡住之后跳过错过的周期，不再因为 `target_time > now` 断言失败而崩溃 |
| `feat(examples)` | `examples/cfg/so101_feeding.py`、`examples/cfg/__init__.py` | 工作站配置 `SO101FeedingStation` |
| `feat(examples)` | `examples/align_cameras.py` | 相机对齐工具：保存参考图，以后每次录之前对比画面有没有偏移 |

其他：

- 本地分支 `mac-recording` 存着 macOS 上的连续录制方案，包括 `PynputKeyboard` 节点、终端回车控制和语音提示。在 Linux 上用不到，**这个分支只在本地，没有推送**，留作参考。
- 原版 RIO 在 macOS 上做不到连续录制：只有 `EvdevKeyboard` 提供按键计数 `press_count`，而它依赖 Linux 的 evdev。Linux 上直接用原版就行。

## 3. Linux 环境搭建

1. 拉取代码：
   ```bash
   git fetch origin && git checkout so101-feeding
   uv sync
   ```
2. **串口：** 用 `ls -l /dev/serial/by-id/` 找到两条臂，把 `examples/cfg/so101_feeding.py` 里的 `FOLLOWER_PORT` / `LEADER_PORT` 改成 by-id 路径，插拔后路径不会变。用户要加入 `dialout` 组：`sudo usermod -aG dialout $USER`，然后重新登录。
3. **标定文件：** 把 Mac 上的 `~/.cache/huggingface/lerobot/calibration/` 整个目录拷到 Linux 的同一位置，配置里读的是 `robots/so_follower/follower.json` 和 `teleoperators/so_leader/leader.json`。
4. **相机：** `serial=0/1` 是 OpenCV 的设备编号，在 Linux 上可能对不上，用 `v4l2-ctl --list-devices` 查一下。改完以后运行 `align_cameras` 看画面，确认哪个是 front、哪个是 wrist：wrist 画面里能看到夹爪。
5. **按键：** 配置里用的是 `EvdevKeyboard`，用户要加入 `input` 组：`sudo usermod -aG input $USER`，然后重新登录。不指定设备时用找到的第一个键盘；要指定的话，在 `buttons_cfg` 里加 `device_name="..."`，候选设备可以用 `uv run python -m rio._scripts.list_input_devices` 列出来。如果打不开键盘，约 2 秒后会退回到"一次运行录一条"的模式：Enter 开始，Ctrl-C 保存。
6. **转换环境要单独建（PyAV 版本冲突）：**
   - RIO 录数据用的 robodm 需要 `av<=13.1.0`。到了 av 15，robodm 编码会退回到原始帧，文件体积暴涨。
   - LeRobot 0.6 需要 `av>=15,<16`，要用到 libsvtav1。
   - 所以要另外建一个环境，装 `lerobot[dataset]`、`robodm`、`loguru`，再用 `--no-deps` 装上可编辑模式的 `rio` 和 `rio_hw`。**注意要在 rio 目录外面执行 `uv pip install`**，否则 rio 的 `pyproject.toml` 里 `[tool.uv] override-dependencies` 会悄悄把 av 锁回 13.1。

## 4. 录数据

```bash
STATION=SO101FeedingStation uv run -m examples.align_cameras --save-ref   # 布置定好以后做一次：机械臂在初始姿态，画面里没人
STATION=SO101FeedingStation uv run -m examples.align_cameras              # 每次录之前检查相机有没有动
STATION=SO101FeedingStation uv run -m examples.teleop_leader_follower     # 加 --recorder None 是只练习、不录
```

- 按键：`a` 开始，再按一次 `a` 停止并保存；`c` 删除上一条，只能在两条之间用；Ctrl-C 退出。
- **保存的时候从臂会停住，主臂不要动。** 等状态横幅从黄色 SAVING 变回白色 IDLE 再动；否则保存一结束，从臂会直接跳到主臂的位置，旁边就是人脸。
- 每条的流程：先摆好场景 → `a` → 抓零食 → 抬起 → 送到嘴前 3–5 cm → 人取走（夹爪策略见第 1 节） → 回到初始姿态，停 1 秒 → `a` → 等 IDLE 以后再重新摆场景。
- 规范：
  - 每条 12–25 秒；开头别空等，结尾一定要回到初始姿态。
  - 操作者不能出现在两个相机的画面里。两个相机都朝着人，所以操作者要坐在前置相机那一侧。
  - 场景要有变化：零食按 3×3 格子换位置，人头的位置稍微变一变，可以换几种零食。
  - 做法要一致：同样的顺序，同样的路线风格，停在同样的距离。
- 数量：先录约 50 条，其中约 45 条覆盖 3×3 格子，另外约 5 条演示失败后怎么补救。
- 目录：`data/so101_feeding_v1/`。不要的移到 `rejected/` 子目录，转换器不会读子目录。评估用的数据另外放到 `data/so101_feeding_v1_eval/`。

## 5. 转换为 LeRobot

```bash
<转换环境>/bin/python -m examples.data.convert \
  -i data/so101_feeding_v1 -o <输出目录> \
  --repo-id local/so101_feeding_v1 --mapping so101 \
  --robot-type so101_follower --task "feed the nut"
```

- 输出是 LeRobot v3 格式，视频用 AV1 编码。用 `LeRobotDataset("local/so101_feeding_v1", root=<输出目录>)` 能读回来。
- 如果出现 `filling NaN in N of M frames`，说明那条数据录制时有读数失败，帧数多的话那条就丢掉。
- 加载时如果 torchcodec 报找不到 FFmpeg，LeRobot 会自动改用 pyav，不影响结果。

**单位：** RIO 存的关节角是弧度，夹爪是 0–1；LeRobot 官方的 SO-101 数据用的是角度，夹爪是 0–100。**不要和社区数据集混在一起训练。**部署时用的也必须是同一套单位。

## 6. 训练（LeRobot，实验室 4090）

```bash
lerobot-train --dataset.repo_id=local/so101_feeding_v1 --dataset.root=<输出目录> \
  --policy.type=act --policy.device=cuda --policy.push_to_hub=false \
  --output_dir=outputs/act_so101_feeding_v1
```

## 7. 已知问题

| 问题 | 现象 | 处理 |
|---|---|---|
| 主臂 5 号舵机（wrist_roll）通信不稳 | `Incorrect status packet`、`Failed to read mode for motor 5`；以前会让 teleop 崩溃 | 重新插好线缆；现在有跳过周期的保护，只会打印警告 |
| 夹爪过载导致读数失败 | 人咬住零食往外拽时，从臂夹爪读数约 2 秒变成 NaN | 转换时会自动补；根本解决还是到嘴边张开，夹零食别太用力 |
| 相机帧率低 | 光线暗时实际只有 16–21 fps，30 Hz 录下来有 11–32% 是重复帧 | 加灯以后再测 |
| 保存时被打断 | 保存过程中杀掉进程，会留下 `.vla.temp`（完整的原始数据）和一个残缺的 `.vla` | 一定要等 IDLE 再退出；残留的文件直接删 |
| Rerun 找不到查看器 | `Failed to find Rerun Viewer executable in PATH` | 先激活虚拟环境，或者不加 `--visualizer` |
| **舵机 Phase 寄存器** | RIO 连接时会把舵机 Phase（地址 18）改成 0 | 这两条臂回到 LeRobot 上用之前，**必须先还原**：从臂 1–6 号都是 12；主臂依次是 76, 12, 76, 76, 76, 76。备份在 Mac 的 `~/.cache/huggingface/lerobot/calibration_backup_20261210/phase_original.txt`。还原脚本还没写 |

## 8. 待办

- [ ] 定下嘴边的夹爪策略（第 1 节）
- [ ] 在 Linux 上改串口和相机编号，加好 `dialout` / `input` 组
- [ ] 定好布置，运行 `align_cameras --save-ref`
- [ ] 加灯，重新测相机帧率
- [ ] 正式录 v1（约 50 条）→ 转换 → 训练 ACT
- [ ] 写部署封装：基于 `rio/policies/smolvla.py` 套一个 LeRobot 策略，**加安全限位**，先对着假人或者空位置测试，再靠近人脸
- [ ] 写 Phase 还原脚本（这两条臂回 LeRobot 之前）
