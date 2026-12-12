import os
from dataclasses import dataclass, field

from rio.cfg import Camera, NodeCfg, VisualizerCfg
from rio.cfg.common import RecorderCfg

TASK = "so101_feeding"

# Serial ports. These are the macOS names from the first setup; on Linux use the stable
# `/dev/serial/by-id/...` links (`ls -l /dev/serial/by-id/`) and be in the `dialout` group.
FOLLOWER_PORT = "/dev/tty.usbmodem5B910455151"
LEADER_PORT = "/dev/tty.usbmodem5B790173711"

# LeRobot calibration files, produced by `lerobot-calibrate` with --robot.id=follower / --teleop.id=leader.
_CALIBRATION_DIR = os.path.expanduser("~/.cache/huggingface/lerobot/calibration")
FOLLOWER_CALIBRATION = os.path.join(_CALIBRATION_DIR, "robots", "so_follower", "follower.json")
LEADER_CALIBRATION = os.path.join(_CALIBRATION_DIR, "teleoperators", "so_leader", "leader.json")


@dataclass
class SO101FeedingStation:
    """SO-101 leader-follower station with a front and a wrist USB camera."""

    arm: str = "SoArm"
    arm_cfg: NodeCfg | None = field(
        default_factory=lambda: NodeCfg(
            port=FOLLOWER_PORT,
            model="so101",
            calibration_file=FOLLOWER_CALIBRATION,
            robot_controller="joint_pos",
        )
    )

    gripper: str | None = None

    teleop: str = "SoArm"
    teleop_cfg: NodeCfg = field(
        default_factory=lambda: NodeCfg(
            port=LEADER_PORT,
            model="so101",
            calibration_file=LEADER_CALIBRATION,
            robot_controller="joint_pos",
            motors_enabled=False,  # leader is moved by hand, never commanded
        )
    )
    teleop_module: str = "robots"

    # `serial` is the OpenCV device index.
    cameras: dict[str, Camera] = field(
        default_factory=lambda: {
            "front": Camera(cam_type="Uvc", serial=0, model="usb", resolution=(480, 640)),
            "wrist": Camera(cam_type="Uvc", serial=1, model="usb", resolution=(480, 640)),
        }
    )

    # Refuse to start if the leader and follower poses differ too much.
    check_alignment: bool = True

    arm_latency: float = 0.01
    gripper_latency: float = 0.01
    mw: str = "Thread"
    mp_method: str = "spawn"
    freq: int = 30

    action_space: str = "JOINT_POS"
    embodiment_type: str = "SINGLE_ARM"

    # Recording keys via the Linux input layer (needs the `input` group). With no filter the
    # first keyboard found is used; set `device_name` to pick one, and list candidates with
    # `uv run python -m rio._scripts.list_input_devices`. Default bindings: `a` starts or
    # stops and saves an episode, `c` discards the last one. If no keyboard can be opened,
    # teleop records a single episode per run instead (Enter to start, Ctrl-C to save).
    buttons: str | None = "EvdevKeyboard"
    buttons_module: str = "interfaces"
    buttons_cfg: NodeCfg | None = field(
        default_factory=lambda: NodeCfg(
            grab=False,  # an ordinary keyboard the operator also types on
            freq=100,
            timeout=2.0,  # give up quickly when unavailable rather than stalling startup
        )
    )

    instruction: str = "feed the nut"
    visualizer: str | None = None
    visualizer_cfg: VisualizerCfg = field(default_factory=VisualizerCfg)

    recorder: str | None = "Recorder"
    recorder_cfg: RecorderCfg = field(default_factory=lambda: RecorderCfg(path=f"data/{TASK}/"))
