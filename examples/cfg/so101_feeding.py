import os
import sys
from dataclasses import dataclass, field

from rio.cfg import Camera, NodeCfg, VisualizerCfg
from rio.cfg.common import RecorderCfg

TASK = "so101_feeding"

# Recording keys come from a global pynput listener on macOS (no evdev there) and from the
# Linux input layer elsewhere; both publish the same per-key press counts.
_MACOS = sys.platform == "darwin"

# Serial ports, as named on macOS (`ls /dev/tty.usbmodem*`). On Linux use the stable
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

    # Recording keys (LeRobot-style): right arrow starts an episode or stops and saves it; left
    # arrow drops the take in progress, or deletes the last saved one between episodes.
    # - macOS: keys are seen whichever window has focus, once the app running the terminal
    #   has Accessibility and Input Monitoring permission.
    # - Linux: needs the `input` group; the first keyboard found is used unless `device_name`
    #   is set (list them with `uv run python -m rio._scripts.list_input_devices`).
    # If the keyboard cannot be opened, teleop falls back to the terminal: Enter starts or
    # stops and saves, `d` then Enter deletes the last episode.
    buttons: str | None = "PynputKeyboard" if _MACOS else "EvdevKeyboard"
    buttons_module: str = "control" if _MACOS else "interfaces"
    buttons_cfg: NodeCfg | None = field(
        default_factory=lambda: NodeCfg(
            freq=100,
            timeout=2.0,  # give up quickly when unavailable rather than stalling startup
            **({} if _MACOS else {"grab": False}),  # an ordinary keyboard, also used for typing
        )
    )
    button_bindings: dict[str, str] = field(default_factory=lambda: {"right": "TOGGLE_EPISODE", "left": "DISCARD_LAST"})
    play_sounds: bool = True  # speak recording state changes (macOS `say`)

    instruction: str = "feed the nut"
    visualizer: str | None = None
    visualizer_cfg: VisualizerCfg = field(default_factory=VisualizerCfg)

    recorder: str | None = "Recorder"
    recorder_cfg: RecorderCfg = field(default_factory=lambda: RecorderCfg(path=f"data/{TASK}/"))
