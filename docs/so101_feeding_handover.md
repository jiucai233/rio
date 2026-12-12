# SO-101 喂零食任务：交接文档

> 更新于 2026-12-12。主要开发平台是 **macOS**（Linux 虚拟机的 USB 直通会让控制频率和相机都不稳定，暂时不用）。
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
| `feat(control)` | `rio/control/pynput_keyboard.py`、`rio/control/buttons.py`、`rio/control/__init__.py`、`rio/envs/factory.py` | macOS 键盘节点 `PynputKeyboard`；按键表加了方向键等 |
| `feat(teleop)` | `examples/teleop_leader_follower.py` | 没有按键节点时用终端控制；录制中按"删除"键就是重录；语音提示 |
| `feat(examples)` | `examples/cfg/so101_feeding.py` | 根据系统自动选键盘节点（macOS 用 `PynputKeyboard`，Linux 用 `EvdevKeyboard`），绑定方向键，打开语音提示 |

为什么要加 macOS 键盘节点：原版 RIO 要连续录制，靠的是按键读取 `ButtonPoller`，它需要节点提供每个键的按下次数 `press_count`。原版只有 `EvdevKeyboard` 提供，而它依赖 Linux 的 evdev，所以原版在 macOS 上只能"运行一次录一条"。`PynputKeyboard` 提供同样格式的 `press_count`，RIO 原来的按键逻辑不用改就能用。

## 3. 环境（macOS）

1. **两个虚拟环境（PyAV 版本冲突，必须分开）：**
   - `.venv312`：录数据用，Python 3.12，`av` 13.1。RIO 录数据用的 robodm 需要 `av<=13.1.0`；到了 av 15，robodm 编码会退回到原始帧，文件体积暴涨。
   - `.venv_convert`：转换用，装了 `lerobot[dataset]`、`av` 15.1（带 libsvtav1）、`robodm`、`loguru`，再用 `--no-deps` 装上可编辑模式的 `rio` 和 `rio_hw`。重建时**要在 rio 目录外面执行 `uv pip install`**，否则 rio 的 `pyproject.toml` 里 `[tool.uv] override-dependencies` 会悄悄把 av 锁回 13.1。
   - 这两个环境已经写进 `.git/info/exclude`，不会被提交。直接用 `.venv312/bin/python` 运行：`uv run` 会去同步 `.venv`，不是这两个环境。
2. **串口：** `FOLLOWER_PORT` / `LEADER_PORT` 是 macOS 的 `/dev/tty.usbmodem...`。换了 USB 口如果连不上，用 `ls /dev/tty.usbmodem*` 重新查。
3. **标定文件：** `~/.cache/huggingface/lerobot/calibration/` 下的 `robots/so_follower/follower.json` 和 `teleoperators/so_leader/leader.json`。
4. **相机：** `serial=0` 是前置相机，`serial=1` 是腕部相机（画面里能看到夹爪），`2` 是 Mac 自带的 FaceTime 相机，没用到。插拔或者重启以后编号可能会变，用 `align_cameras` 看一眼就知道。
5. **按键权限：** 系统设置 → 隐私与安全性 → **辅助功能**和**输入监控**，把运行终端的那个 App（Antigravity IDE）加进去，然后完全退出 App 再重新打开。没有权限的话，启动约 2 秒后会提示 `key presses are blocked`，自动退回到终端控制。
6. **Rerun 可视化：** 先 `source .venv312/bin/activate`，否则会找不到 `rerun` 查看器（`Failed to find Rerun Viewer executable in PATH`）。

要换到 Linux 的话：串口改成 `/dev/serial/by-id/...`，用户加入 `dialout` 和 `input` 组，相机编号用 `v4l2-ctl --list-devices` 重新查。键盘节点会自动换成 `EvdevKeyboard`，方向键照样能用。

## 4. 录数据

```bash
STATION=SO101FeedingStation .venv312/bin/python -m examples.align_cameras --save-ref   # 布置定好以后做一次：机械臂在初始姿态，画面里没人
STATION=SO101FeedingStation .venv312/bin/python -m examples.align_cameras              # 每次录之前检查相机有没有动
STATION=SO101FeedingStation .venv312/bin/python -m examples.teleop_leader_follower     # 加 --recorder None 是只练习、不录
```

| 按键 | 作用 |
|---|---|
| **→** | 开始录一条；再按一次，停止并保存 |
| **←**（录制中） | 这条不要了：结束后自动删掉 |
| **←**（两条之间） | 删除上一条已经保存的 |
| Ctrl-C | 退出；正在录的话，会先把这条存下来 |

- 按键在哪个窗口都能生效，所以可以一直看着可视化窗口操作。也正因为这样，录数据时别把文本编辑器放在前台，方向键会挪动那里的光标。
- 退回到终端控制时：Enter 开始，再按 Enter 停止并保存；输入 `d` 再回车，删除上一条。
- 语音提示："Recording" 是在录，"Saving, hold still" 是在保存，"Ready" 是可以录下一条了。
- **保存的时候从臂会停住，主臂不要动。** 听到 "Ready"（横幅从黄色 SAVING 变回白色 IDLE）再动；否则保存一结束，从臂会直接跳到主臂的位置，旁边就是人脸。也要等 "Ready" 再按 Ctrl-C 退出。
- 每条的流程：先摆好场景 → **→** → 抓零食 → 抬起 → 送到嘴前 3–5 cm → 人取走（夹爪策略见第 1 节） → 回到初始姿态，停 1 秒 → **→** → 等 "Ready" 以后再重新摆场景。
- 规范：
  - 每条 12–25 秒；开头别空等，结尾一定要回到初始姿态。
  - 操作者不能出现在两个相机的画面里。两个相机都朝着人，所以操作者和主臂要放在前置相机那一侧。
  - 场景要有变化：零食按 3×3 格子换位置，人头的位置稍微变一变，可以换几种零食。
  - 做法要一致：同样的顺序，同样的路线风格，停在同样的距离。
- 数量：先录约 50 条，其中约 45 条覆盖 3×3 格子，另外约 5 条演示失败后怎么补救。
- 目录：录完的数据在 `data/so101_feeding/`（配置里的 `recorder_cfg.path`），一批录完后改名为 `data/so101_feeding_v1/`。不要的移到 `rejected/` 子目录，转换器不会读子目录。评估用的数据另外放到 `data/so101_feeding_v1_eval/`。

## 5. 转换为 LeRobot

```bash
.venv_convert/bin/python -m examples.data.convert \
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
| **舵机 Phase 寄存器** | RIO 连接时会把舵机 Phase（地址 18）改成 0 | 这两条臂回到 LeRobot 上用之前，**必须先还原**：从臂 1–6 号都是 12；主臂依次是 76, 12, 76, 76, 76, 76。备份在 `~/.cache/huggingface/lerobot/calibration_backup_20261210/phase_original.txt`。还原脚本还没写 |

## 8. 待办

- [ ] 定下嘴边的夹爪策略（第 1 节）
- [ ] 给终端所在的 App 开辅助功能和输入监控权限，在真机上试一遍方向键录制
- [ ] 定好布置，运行 `align_cameras --save-ref`
- [ ] 加灯，重新测相机帧率
- [ ] 正式录 v1（约 50 条）→ 转换 → 训练 ACT
- [ ] 写部署封装：基于 `rio/policies/smolvla.py` 套一个 LeRobot 策略，**加安全限位**，先对着假人或者空位置测试，再靠近人脸
- [ ] 写 Phase 还原脚本（这两条臂回 LeRobot 之前）
