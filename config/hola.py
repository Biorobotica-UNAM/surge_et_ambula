#!/usr/bin/env python3

import subprocess
import shutil
from pathlib import Path

# ========================================
# Session configuration
# ========================================

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG = SCRIPT_DIR / "tmux.conf"

SERVER = "robotics"
SESSION = "test"
WINDOW = "main"

# ========================================
# Layout configuration
# ========================================

TOP_HEIGHT = 18
SUPERVISOR_HEIGHT = 17
VISION_HEIGHT = 50
HRI_HEIGHT = 15

SUPERVISOR_LEFT_WIDTH = 50

VISION_LEFT_WIDTH = 33
VISION_RIGHT_WIDTH = 33

HRI_LEFT_WIDTH = 50

# ========================================
# TMUX function
# ========================================

def tmux_cmd(*args, capture=False):

    result = subprocess.run(
        ["tmux", "-L", SERVER, "-f", str(CONFIG), *args],
        check=True,
        capture_output=capture,
        text=True
    )

    if capture:
        return result.stdout.strip()


# ========================================
# Split function
# ========================================

def split_pane(pane, direction, percentage):

    return tmux_cmd(
        "split-window",
        direction,
        "-t", pane,
        "-l", f"{percentage}%",
        "-P", "-F", "#{pane_id}",
        capture=True
    )


# ========================================
# Create layout
# ========================================

def create_layout():

    cols, rows = shutil.get_terminal_size()

    split1 = 100 - TOP_HEIGHT

    split2 = round(
        100 * (VISION_HEIGHT + HRI_HEIGHT)
        / (SUPERVISOR_HEIGHT + VISION_HEIGHT + HRI_HEIGHT)
    )

    split3 = round(
        100 * HRI_HEIGHT
        / (VISION_HEIGHT + HRI_HEIGHT)
    )

    panes = {}

    panes["tem1"] = tmux_cmd(
        "new-session", "-d",
        "-s", SESSION,
        "-n", WINDOW,
        "-x", str(cols),
        "-y", str(rows),
        "-P", "-F", "#{pane_id}",
        capture=True
    )

    # Vertical splits

    panes["tem2"] = split_pane(panes["tem1"], "-v", split1)
    panes["tem3"] = split_pane(panes["tem2"], "-v", split2)
    panes["tem4"] = split_pane(panes["tem3"], "-v", split3)

    # Horizontal splits

    panes["tem5"] = split_pane(
        panes["tem2"], "-h",
        100 - SUPERVISOR_LEFT_WIDTH
    )

    panes["tem6"] = split_pane(
        panes["tem3"], "-h",
        100 - VISION_LEFT_WIDTH
    )

    panes["tem7"] = split_pane(
        panes["tem6"], "-h",
        round(100 * VISION_RIGHT_WIDTH / (100 - VISION_LEFT_WIDTH))
    )

    panes["tem8"] = split_pane(
        panes["tem4"], "-h",
        100 - HRI_LEFT_WIDTH
    )

    # Pane titles

    for name, pane_id in panes.items():

        tmux_cmd(
            "select-pane",
            "-t", pane_id,
            "-T", name
        )

    return panes


# ========================================
# Dynamic layout
# ========================================

def configure_dynamic_layout(panes):

    commands = [
        f"resize-pane -t {panes['tem1']} -y {TOP_HEIGHT}%",
        f"resize-pane -t {panes['tem2']} -y {SUPERVISOR_HEIGHT}%",
        f"resize-pane -t {panes['tem3']} -y {VISION_HEIGHT}%",

        f"resize-pane -t {panes['tem2']} -x {SUPERVISOR_LEFT_WIDTH}%",
        f"resize-pane -t {panes['tem3']} -x {VISION_LEFT_WIDTH}%",
        f"resize-pane -t {panes['tem7']} -x {VISION_RIGHT_WIDTH}%",
        f"resize-pane -t {panes['tem4']} -x {HRI_LEFT_WIDTH}%"
    ]

    resize_cmd = "; ".join(commands)

    guard = (
        "#{&&:#{==:#{window_panes},8},"
        "#{==:#{window_zoomed_flag},0}}"
    )

    tmux_cmd(
        "if-shell", "-F",
        "-t", panes["tem1"],
        guard,
        resize_cmd
    )

    hook_cmd = (
        f"if-shell -F -t {panes['tem1']} "
        f"'{guard}' '{resize_cmd}'"
    )

    try:

        tmux_cmd(
            "set-hook", "-w",
            "-t", f"{SESSION}:{WINDOW}",
            "window-resized",
            hook_cmd
        )

    except subprocess.CalledProcessError:

        tmux_cmd(
            "set-hook",
            "-t", SESSION,
            "client-resized",
            hook_cmd
        )

    tmux_cmd(
        "set-hook",
        "-t", SESSION,
        "client-attached",
        hook_cmd
    )


# ========================================
# Main
# ========================================

def main():

    panes = create_layout()

    configure_dynamic_layout(panes)

    tmux_cmd("select-pane", "-t", panes["tem1"])

    tmux_cmd("attach-session", "-t", SESSION)


if __name__ == "__main__":
    main()
