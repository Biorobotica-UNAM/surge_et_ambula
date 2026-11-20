#!/bin/bash

set -eu

# ========================================
# Session configuration
# ========================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

CONFIG="$SCRIPT_DIR/tmux.conf"

SERVER="robotics"
SESSION="test"
WINDOW="main"

# ========================================
# Layout configuration (percentages)
# ========================================

EXECUTOR_HEIGHT=18
SUPERVISOR_HEIGHT=17
VISION_HEIGHT=50

VISION_WIDTH=33
MANIPULATION_WIDTH=33
PLANNER_WIDTH=50
HARDWARE_WIDTH=50

# ========================================
# TMUX function
# ========================================

tmux_cmd()
{
    tmux -L "$SERVER" -f "$CONFIG" "$@"
}

# ========================================
# Create session (EXECUTOR)
# ========================================
EXECUTOR=$(tmux_cmd new-session -d \
    -s "$SESSION" \
    -n "$WINDOW" \
    -x "$(tput cols)" \
    -y "$(tput lines)" \
    -P -F "#{pane_id}")


# ========================================
# Create panes; first create rows
# ========================================
SUPERVISOR=$(tmux_cmd split-window -v \
    -t "$EXECUTOR" -l 82% \
    -P -F "#{pane_id}")

VISION=$(tmux_cmd split-window -v \
    -t "$SUPERVISOR" -l 79% \
    -P -F "#{pane_id}")

HRI=$(tmux_cmd split-window -v \
    -t "$VISION" -l 23% \
    -P -F "#{pane_id}")

# ========================================
# Create panes; then create columns
# ========================================
PLANNER=$(tmux_cmd split-window -h \
    -t "$SUPERVISOR" -l 50% \
    -P -F "#{pane_id}")

NAVIGATION=$(tmux_cmd split-window -h \
    -t "$VISION" -l 67% \
    -P -F "#{pane_id}")

MANIPULATION=$(tmux_cmd split-window -h \
    -t "$NAVIGATION" -l 50% \
    -P -F "#{pane_id}")

HARDWARE=$(tmux_cmd split-window -h \
    -t "$HRI" -l 50% \
    -P -F "#{pane_id}")

# ========================================
# Pane titles
# ========================================
tmux_cmd select-pane -t "$EXECUTOR" -T "Executor"
tmux_cmd select-pane -t "$SUPERVISOR" -T "Supervisor"
tmux_cmd select-pane -t "$PLANNER" -T "Planner"
tmux_cmd select-pane -t "$VISION" -T "Vision"
tmux_cmd select-pane -t "$NAVIGATION" -T "Navigation"
tmux_cmd select-pane -t "$MANIPULATION" -T "Manipulation"
tmux_cmd select-pane -t "$HRI" -T "HRI"
tmux_cmd select-pane -t "$HARDWARE" -T "Hardware"

# ========================================
# Dynamic layout
# ========================================

RESIZE_CMD="\
resize-pane -t $EXECUTOR -y ${EXECUTOR_HEIGHT}%; \
resize-pane -t $SUPERVISOR -y ${SUPERVISOR_HEIGHT}%; \
resize-pane -t $VISION -y ${VISION_HEIGHT}%; \
resize-pane -t $PLANNER -x ${PLANNER_WIDTH}%; \
resize-pane -t $VISION -x ${VISION_WIDTH}%; \
resize-pane -t $MANIPULATION -x ${MANIPULATION_WIDTH}%; \
resize-pane -t $HARDWARE -x ${HARDWARE_WIDTH}%"




# Avoid resizing when zoomed or when the
# number of panes has changed

GUARD='#{&&:#{==:#{window_panes},8},#{==:#{window_zoomed_flag},0}}'

# Apply initial layout

tmux_cmd if-shell -F -t "$EXECUTOR" "$GUARD" "$RESIZE_CMD"

# ========================================
# Automatic resizing
# ========================================

HOOK_CMD="if-shell -F -t $EXECUTOR '$GUARD' \
'run-shell -b -d 0.1 -C \"$RESIZE_CMD\"'"

# Modern tmux versions
# Fall back to client-resized on older versions

if ! tmux_cmd set-hook -w -t "$SESSION:$WINDOW" \
    window-resized "$HOOK_CMD" 2>/dev/null; then

    tmux_cmd set-hook -t "$SESSION" \
        client-resized "$HOOK_CMD"

fi

# Recalculate when attaching a client

tmux_cmd set-hook -t "$SESSION" \
    client-attached "$HOOK_CMD"

# ========================================
# Attach session
# ========================================

tmux_cmd select-pane -t "$EXECUTOR"
tmux_cmd attach-session -t "$SESSION"