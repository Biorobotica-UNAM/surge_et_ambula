#!/usr/bin/env python3

import os
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from launch import LaunchDescription
from ament_index_python.packages import get_package_share_directory
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


# ========================================
# Session configuration
# ========================================

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG = SCRIPT_DIR / '../config/tmux.conf'

SERVER = 'robotics'
SESSION = 'test'
WINDOW = 'main'

# ========================================
# Global ROS 2 launch arguments
# ========================================

GLOBAL_ARGS = {
    'use_sim_time': 'false',
    'namespace_supervisor': 'supervisor',
    'namespace_executor': 'executor',
    'namespace_planning': 'planning',
    'namespace_navigation': 'navigation',
    'namespace_manipulation': 'manipulation',
    'namespace_hardware': 'hardware',
    'namespace_hri': 'hri',
    'namespace_vision': 'vision',
    'namespace_tasks': 'tasks',
    'namespace_knowledge': 'knowledge',
    'use_nav': 'true',
    'mapless': 'false',
    'use_takeshi': 'true',
    'plan_name': 'default_plan',
}

BOOLEAN_ARGS = {'use_sim_time', 'use_nav', 'mapless', 'use_takeshi'}

# ========================================
# XML launch file for each pane
# ========================================

# EDIT THIS TABLE to match your actual packages and XML filenames.
# Format: pane: (package, path relative to package share, argument aliases)
# Aliases are child XML argument -> global argument, for example:
# {'namespace': 'namespace_executor'} if the XML declares <arg name="namespace"/>.
# Global arguments with identical names are forwarded automatically.
PANEL_LAUNCHES = {
    #'Executor'      : ('surge_et_ambula', 'launch/executor.launch.xml', {}),
    #'Supervisor'    : ('surge_et_ambula', 'launch/supervisor.launch.xml', {}),
    #'Planner'       : ('surge_et_ambula', 'launch/planning.launch.xml', {}),
    #'Vision'        : ('surge_et_ambula', 'launch/vision.launch.xml', {}),
    'Navigation'    : ('surge_et_ambula', 'launch/navigation.launch.xml', {}),
    #'Manipulation'  : ('surge_et_ambula', 'launch/manipulation.launch.xml', {}),
    'HRI'           : ('surge_et_ambula', 'launch/hri.launch.xml', {}),
    'Hardware'      : ('surge_et_ambula', 'launch/hardware.launch.xml', {}),
}


# ========================================
# Layout configuration (percentages)
# ========================================

EXECUTOR_HEIGHT = 18
SUPERVISOR_HEIGHT = 17
VISION_HEIGHT = 50

VISION_WIDTH = 33
MANIPULATION_WIDTH = 33
PLANNER_WIDTH = 50
HARDWARE_WIDTH = 50

GUARD = '#{&&:#{==:#{window_panes},8},#{==:#{window_zoomed_flag},0}}'

# ========================================
# TMUX function
# ========================================


class TmuxError(RuntimeError):
    """Preserve tmux's error output in ROS 2 launch logs."""


def tmux_cmd(*args, capture=False):
    command = ['tmux', '-L', SERVER, '-f', str(CONFIG), *args]

    try:
        result = subprocess.run(
            command,
            check=True,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or '').strip()
        raise TmuxError(
            f'tmux {shlex.join(args)} failed (exit {exc.returncode}): '
            f'{detail or "No error output from tmux"}'
        ) from exc

    if result.stderr:
        print(result.stderr, file=sys.stderr, end='')

    if capture:
        return result.stdout.strip()


def session_exists():
    result = subprocess.run(
        ['tmux', '-L', SERVER, '-f', str(CONFIG),
         'has-session', '-t', f'={SESSION}'],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0


# ========================================
# Split function
# ========================================


def split_pane(pane, direction, percentage):
    return tmux_cmd(
        'split-window',
        direction,
        '-t', pane,
        '-l', f'{percentage}%',
        '-P', '-F', '#{pane_id}',
        capture=True
    )


# ========================================
# Terminal dimensions
# ========================================


def terminal_size():
    try:
        with open('/dev/tty', 'rb', buffering=0) as tty:
            return os.get_terminal_size(tty.fileno())
    except OSError:
        return shutil.get_terminal_size(fallback=(120, 40))


# ========================================
# Create layout
# ========================================


def create_layout():
    size = terminal_size()

    # Create session (Executor).
    executor = tmux_cmd(
        'new-session', '-d',
        '-s', SESSION,
        '-n', WINDOW,
        '-x', str(size.columns),
        '-y', str(size.lines),
        '-P', '-F', '#{pane_id}',
        capture=True
    )

    # First create rows.
    supervisor = split_pane(executor, '-v', 82)
    vision = split_pane(supervisor, '-v', 79)
    hri = split_pane(vision, '-v', 23)

    # Then create columns.
    planner = split_pane(supervisor, '-h', 50)
    navigation = split_pane(vision, '-h', 67)
    manipulation = split_pane(navigation, '-h', 50)
    hardware = split_pane(hri, '-h', 50)

    panes = {
        'Executor': executor,
        'Supervisor': supervisor,
        'Planner': planner,
        'Vision': vision,
        'Navigation': navigation,
        'Manipulation': manipulation,
        'HRI': hri,
        'Hardware': hardware,
    }

    # Pane titles.
    for name, pane in panes.items():
        tmux_cmd('select-pane', '-t', pane, '-T', name)

    # Dynamic layout (same resize order as the Bash script).
    resize_cmd = '; '.join([
        f'resize-pane -t {executor} -y {EXECUTOR_HEIGHT}%',
        f'resize-pane -t {supervisor} -y {SUPERVISOR_HEIGHT}%',
        f'resize-pane -t {vision} -y {VISION_HEIGHT}%',
        f'resize-pane -t {planner} -x {PLANNER_WIDTH}%',
        f'resize-pane -t {vision} -x {VISION_WIDTH}%',
        f'resize-pane -t {manipulation} -x {MANIPULATION_WIDTH}%',
        f'resize-pane -t {hardware} -x {HARDWARE_WIDTH}%',
    ])

    # Avoid resizing when zoomed or the number of panes changes.
    tmux_cmd('if-shell', '-F', '-t', executor, GUARD, resize_cmd)

    # Automatic resizing, with compatibility fallback.
    hook_cmd = (
        f"if-shell -F -t {executor} '{GUARD}' "
        f"'run-shell -b -d 0.1 -C \"{resize_cmd}\"'"
    )

    try:
        tmux_cmd(
            'set-hook', '-w', '-t', f'{SESSION}:{WINDOW}',
            'window-resized', hook_cmd,
            capture=True
        )
    except TmuxError:
        tmux_cmd(
            'set-hook', '-t', SESSION,
            'client-resized', hook_cmd
        )

    # Recalculate when attaching a client.
    tmux_cmd(
        'set-hook', '-t', SESSION,
        'client-attached', hook_cmd
    )

    return panes


# ========================================
# Execute a shell command inside a pane
# ========================================


def send_command(pane, command):
    tmux_cmd('send-keys', '-t', pane, '-l', command)
    tmux_cmd('send-keys', '-t', pane, 'Enter')


def build_panel_commands(values):
    """Validate XML files and forward only their top-level declared arguments."""
    commands = {}

    for name, (package, relative_path, aliases) in PANEL_LAUNCHES.items():
        try:
            xml_path = Path(get_package_share_directory(package)) / relative_path
            root = ET.parse(xml_path).getroot()
        except (LookupError, OSError, ET.ParseError) as exc:
            raise RuntimeError(
                f'{name}: cannot load {package}/{relative_path}: {exc}. '
                'Check PANEL_LAUNCHES and install the XML launch files.'
            ) from exc

        if root.tag != 'launch':
            raise RuntimeError(f'{name}: expected <launch> root in {xml_path}')

        declared = {
            arg.attrib['name'] for arg in root.findall('arg')
            if 'name' in arg.attrib
        }

        # Same-name globals, then explicitly configured child-to-global aliases.
        argument_map = {key: key for key in values if key in declared}
        for child_arg, global_arg in aliases.items():
            if child_arg not in declared or global_arg not in values:
                raise RuntimeError(
                    f'{name}: invalid argument alias {child_arg}:={global_arg}'
                )
            argument_map[child_arg] = global_arg

        # Absolute path avoids ambiguity if a package has duplicate filenames.
        argv = ['ros2', 'launch', str(xml_path)]
        argv.extend(
            f'{child_arg}:={values[global_arg]}'
            for child_arg, global_arg in argument_map.items()
        )

        # Quote each argument for the shell running in the tmux pane.
        commands[name] = shlex.join(argv)

    return commands


def launch_panels(panes, commands):
    for name, pane in panes.items():
        send_command(pane, f'echo {shlex.quote(name)}; {commands[name]}')


# ========================================
# Attach session to the real terminal
# ========================================


def get_terminal_path():
    # Linux: /dev/tty is an alias. tmux requires the actual terminal
    # device (for example /dev/pts/3), not the alias itself.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            path = os.ttyname(stream.fileno())
        except (OSError, ValueError, AttributeError):
            continue
        if path != '/dev/tty':
            return path

    # ROS 2 can redirect all standard streams. Find the controlling
    # terminal of this process even when that happens.
    result = subprocess.run(
        ['ps', '-o', 'tty=', '-p', str(os.getpid())],
        capture_output=True,
        text=True,
        check=True,
    )
    name = result.stdout.strip()
    if name and name != '?' and name != '-':
        path = str(Path('/dev') / name)
        if path != '/dev/tty' and os.path.exists(path):
            return path

    raise RuntimeError(
        'No usable terminal found. Launch with attach:=false, then run '
        f'tmux -L {SERVER} attach-session -t {SESSION} manually.'
    )


def attach_session(terminal_path):
    """Return a managed ROS 2 action; don't block OpaqueFunction."""
    # ExecuteProcess normally uses redirected streams. Reopen the actual TTY
    # in a small shell wrapper and replace it with the tmux client.
    return ExecuteProcess(
        cmd=[
            'bash', '-c', 'tty=$1; shift; exec "$@" < "$tty" > "$tty" 2>&1',
            'tmux-attach', terminal_path,
            'tmux', '-L', SERVER, '-f', str(CONFIG),
            'attach-session', '-t', SESSION,
        ],
        name='tmux_attach',
        output='screen',
    )


# ========================================
# ROS 2 launch setup
# ========================================


def launch_setup(context, *args, **kwargs):
    attach = LaunchConfiguration('attach').perform(context).lower() == 'true'
    reset = LaunchConfiguration('reset').perform(context).lower() == 'true'

    if not CONFIG.is_file():
        raise FileNotFoundError(f'tmux configuration not found: {CONFIG}')

    # Resolve the real TTY before creating the session.
    terminal_path = get_terminal_path() if attach else None
    if terminal_path is not None:
        with open(terminal_path, 'r+b', buffering=0) as tty:
            if not os.isatty(tty.fileno()):
                raise RuntimeError(f'Not a terminal: {terminal_path}')

    # Resolve and validate child launches before creating or resetting session.
    values = {
        name: LaunchConfiguration(name).perform(context)
        for name in GLOBAL_ARGS
    }
    commands = build_panel_commands(values)

    rviz_config = (
        Path(get_package_share_directory('surge_et_ambula'))
        / 'rviz' / 'justina.rviz'
    )
    if not rviz_config.is_file():
        raise FileNotFoundError(f'RViz configuration not found: {rviz_config}')

    if session_exists():
        if not reset:
            raise RuntimeError(
                f"tmux session '{SESSION}' already exists on server '{SERVER}'. "
                f"Use 'tmux -L {SERVER} attach-session -t {SESSION}' to attach, "
                "or relaunch with reset:=true to terminate that session "
                "and recreate the layout."
            )
        tmux_cmd('kill-session', '-t', f'={SESSION}')

    panes = create_layout()
    launch_panels(panes, commands)
    tmux_cmd('select-pane', '-t', panes['Executor'])

    actions = [
        Node(
            package='rviz2',
            executable='rviz2',
            name='rviz2',
            output='screen',
            arguments=['-d', str(rviz_config)],
            parameters=[{'use_sim_time': values['use_sim_time'].lower() == 'true'}],
            remappings=[('/hardware/robot_description', '/robot_description')],
        ),
    ]

    if attach:
        actions.append(attach_session(terminal_path))

    return actions


# ========================================
# ROS 2 launch entry point
# ========================================


def generate_launch_description():
    global_arguments = [
        DeclareLaunchArgument(
            name,
            default_value=default,
            **({'choices': ['true', 'false']} if name in BOOLEAN_ARGS else {}),
        )
        for name, default in GLOBAL_ARGS.items()
    ]

    return LaunchDescription([
        *global_arguments,
        DeclareLaunchArgument(
            'attach',
            default_value='true',
            choices=['true', 'false'],
            description='Attach the tmux session to the current terminal.'
        ),
        DeclareLaunchArgument(
            'reset',
            default_value='false',
            choices=['true', 'false'],
            description='Terminate an existing session and recreate the layout.'
        ),
        OpaqueFunction(function=launch_setup),
    ])