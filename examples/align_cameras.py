"""Check that the station cameras are still where they were when data collection started.

Save one reference frame per camera once the layout is final, then before each session
compare the live view against it: the window shows the live frame next to a 50/50 blend
with the reference, and the estimated pixel shift between them. Move the camera until
the blend looks sharp (no ghosting) and the shift is close to zero.

The wrist camera can be checked too: the gripper jaws sit at a fixed place in its image,
so compare with the gripper at the same opening and ignore the background.

Usage:
    STATION=SO101FeedingStation uv run python -m examples.align_cameras            # compare
    STATION=SO101FeedingStation uv run python -m examples.align_cameras --save-ref # overwrite refs

Keys: `s` saves the current frames as the new references, `q` quits.
"""

import multiprocessing as mp
import os
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import tyro
from rio_hw import time

import rio.envs.factory as F


def estimate_shift(ref: np.ndarray, live: np.ndarray) -> tuple[float, float, float]:
    """Estimate the translation between two RGB frames with phase correlation.

    Args:
        ref: Reference frame.
        live: Current frame, same size as ref.

    Returns:
        Shift in pixels (dx, dy) of live relative to ref, and the correlation response
        (close to 1 when the frames match well, low when the scene changed a lot).
    """
    a = cv2.cvtColor(ref, cv2.COLOR_RGB2GRAY).astype(np.float32)
    b = cv2.cvtColor(live, cv2.COLOR_RGB2GRAY).astype(np.float32)
    window = cv2.createHanningWindow(a.shape[::-1], cv2.CV_32F)
    (dx, dy), response = cv2.phaseCorrelate(a, b, window)
    return dx, dy, response


def make_panel(name: str, live: np.ndarray, ref: np.ndarray | None) -> np.ndarray:
    """Build the live | blend panel for one camera, as a BGR image for display.

    Args:
        name: Camera name shown in the panel.
        live: Current RGB frame.
        ref: Reference RGB frame, or None if none was saved yet.

    Returns:
        BGR image with the live frame on the left and the blend on the right.
    """
    if ref is None or ref.shape != live.shape:
        right = np.zeros_like(live)
        text, color = "no reference: press s to save", (0, 0, 255)
    else:
        right = cv2.addWeighted(live, 0.5, ref, 0.5, 0)
        dx, dy, response = estimate_shift(ref, live)
        ok = abs(dx) < 3 and abs(dy) < 3
        text = f"shift dx={dx:+.1f}px dy={dy:+.1f}px match={response:.2f}"
        color = (0, 200, 0) if ok else (0, 0, 255)
    panel = cv2.cvtColor(np.concatenate([live, right], axis=1), cv2.COLOR_RGB2BGR)
    cv2.putText(panel, f"{name}: live | blend with reference", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
    cv2.putText(panel, text, (10, panel.shape[0] - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
    return panel


def main(args):
    """Stream the station cameras and compare them with the saved references.

    Args:
        args: Station config holding the camera definitions, plus `save_ref` to overwrite
            the references with the first frames received.
    """
    ref_dir = Path("data") / "camera_refs" / os.environ["STATION"]
    save_ref = args.save_ref
    ref_dir.mkdir(parents=True, exist_ok=True)
    cam_servers, cam_clients = F.make_cameras(args.mw, args.cameras)
    from rio_hw.middleware import ServerManager

    with ServerManager(args.mw, list(cam_servers.values())), F.init_clients(cam_clients) as cams:
        refs = {}
        for name in cams:
            image = cv2.imread(str(ref_dir / f"{name}.png"))  # None when missing or unreadable
            refs[name] = cv2.cvtColor(image, cv2.COLOR_BGR2RGB) if image is not None else None

        rate = time.Rate(10)
        while True:
            frames = {name: cam.get_state()["color"] for name, cam in cams.items()}
            frames = {name: np.asarray(f, dtype=np.uint8) for name, f in frames.items() if f is not None}
            if not frames:
                rate.sleep()
                continue

            key = cv2.waitKey(1) & 0xFF
            if save_ref or key == ord("s"):
                for name, frame in frames.items():
                    cv2.imwrite(str(ref_dir / f"{name}.png"), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
                    refs[name] = frame
                print(f"Saved references for {list(frames)} to {ref_dir}")
                save_ref = False
            if key == ord("q"):
                break

            panels = [make_panel(name, frame, refs.get(name)) for name, frame in frames.items()]
            view = np.concatenate(panels, axis=0)
            view = cv2.resize(view, None, fx=0.7, fy=0.7)
            cv2.imshow("align cameras (s: save reference, q: quit)", view)
            rate.sleep()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    from examples import get_station_cfg

    @dataclass
    class Args(get_station_cfg()):
        save_ref: bool = False

    args = tyro.cli(Args)
    mp.set_start_method(args.mp_method, force=True)
    main(args)
