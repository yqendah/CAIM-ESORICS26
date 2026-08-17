#!/usr/bin/env bash
#
# start_all.sh
#
# Launches CARLA, the interactive scenario runner, the risk monitor, and the attack launcher.
# The attacker pane waits for results/scenario_state.json and prompts the user before launching.
# Supports GUI terminals (gnome-terminal/xterm/konsole) or a tmux session (--tmux).
#
# Usage:
#   ./start_all.sh --carla-root /path/to/Carla
#   ./start_all.sh --carla-root /path/to/Carla --tmux
#

set -e

CARLA_ROOT=""
STATE_FILE="results/scenario_state.json"
PYTHON=python3
USE_TMUX=0
TMUX_SESSION="carla_experiment"
CARLA_HOST="localhost"
CARLA_PORT=2000

function usage() {
  cat <<EOF
Usage:
  $0 --carla-root /path/to/Carla [--tmux] [--python python3]
Options:
  --carla-root   Path to CARLA installation directory (contains CarlaUE4.sh / CarlaUE5.sh)
  --tmux         Use tmux (headless) instead of GUI terminals
  --python       Python executable to use (default: python3)
EOF
  exit 1
}

# Parse arguments
while [[ $# -gt 0 ]]; do
  key="$1"
  case $key in
    --carla-root) CARLA_ROOT="$2"; shift; shift;;
    --tmux) USE_TMUX=1; shift;;
    --python) PYTHON="$2"; shift; shift;;
    *) echo "[ERROR] Unknown argument: $1"; usage;;
  esac
done

if [[ -z "$CARLA_ROOT" ]]; then
  echo "[ERROR] CARLA root not provided."
  usage
fi

# Detect CARLA binary
if [[ -x "${CARLA_ROOT}/CarlaUE4.sh" ]]; then
  CARLA_BIN="${CARLA_ROOT}/CarlaUE4.sh"
elif [[ -x "${CARLA_ROOT}/CarlaUE5.sh" ]]; then
  CARLA_BIN="${CARLA_ROOT}/CarlaUE5.sh"
else
  echo "[ERROR] Could not find CarlaUE4.sh or CarlaUE5.sh inside CARLA_ROOT (${CARLA_ROOT})."
  exit 1
fi

echo "[INFO] CARLA binary: ${CARLA_BIN}"
echo "[INFO] Use tmux: ${USE_TMUX}"

###############################################################
# TMUX MODE
###############################################################
if [[ "$USE_TMUX" -eq 1 ]]; then
  if ! command -v tmux >/dev/null 2>&1; then
    echo "[ERROR] tmux not found. Install tmux or run without --tmux."
    exit 1
  fi

  # Clean up existing session if found
  if tmux has-session -t "$TMUX_SESSION" 2>/dev/null; then
    echo "[WARN] tmux session ${TMUX_SESSION} already exists. Terminating existing session."
    tmux kill-session -t "$TMUX_SESSION"
    sleep 1
  fi

  echo "[INFO] Creating tmux session: ${TMUX_SESSION}"

  # create CARLA window: run CARLA in background inside the pane so tmux can continue
  tmux new-session -d -s "$TMUX_SESSION" -n carla "cd \"$CARLA_ROOT\"; echo '[INFO] Starting CARLA server...'; nohup \"$CARLA_BIN\" > /dev/null 2>&1 & echo '[INFO] CARLA launched in background'; bash"

  echo "[INFO] Waiting for CARLA server to become ready on ${CARLA_HOST}:${CARLA_PORT}..."
  MAX_WAIT=120
  COUNT=0
  until timeout 1 bash -c "echo > /dev/tcp/${CARLA_HOST}/${CARLA_PORT}" >/dev/null 2>&1; do
    sleep 1
    printf "."
    COUNT=$((COUNT + 1))
    if [[ "$COUNT" -ge "$MAX_WAIT" ]]; then
      echo ""
      echo "[ERROR] Timed out waiting for CARLA to start."
      tmux kill-session -t "$TMUX_SESSION"
      exit 1
    fi
  done
  echo ""
  echo "[OK] CARLA is ready."

  # start scenario runner window
  tmux new-window -t "$TMUX_SESSION" -n scenario "cd \"$(pwd)\"; echo '[INFO] Starting interactive scenario runner...'; ${PYTHON} run_interactive.py; echo '[INFO] scenario exited'; bash"

  # start risk monitor window
  tmux new-window -t "$TMUX_SESSION" -n risk "cd \"$(pwd)\"; echo '[INFO] Starting risk monitor...'; ${PYTHON} -m risk.risk_monitor --state \"${STATE_FILE}\"; echo '[INFO] risk monitor exited'; bash"

  # start attacker window but delay launching remote_launcher until state file exists;
  # prompt the user to press Enter before launching the attack launcher
  tmux new-window -t "$TMUX_SESSION" -n attacker "cd \"$(pwd)\"; echo '[INFO] Attacker pane waiting for scenario state file: ${STATE_FILE}'; \
  while [ ! -f \"${STATE_FILE}\" ]; do printf '.'; sleep 1; done; echo ''; echo '[INFO] State file detected.'; read -p \"Press Enter to launch attack...\" dummy; \
  echo '[INFO] Launching attack launcher'; ${PYTHON} -m attacks.remote_launcher --state \"${STATE_FILE}\"; echo '[INFO] attack launcher exited'; bash"

  echo ""
  echo "[OK] Launched tmux session with windows: carla / scenario / risk / attacker"
  echo "[INFO] Attach with: tmux attach -t ${TMUX_SESSION}"
  echo "[INFO] Terminate session with: tmux kill-session -t ${TMUX_SESSION}"
  # exit 0
fi

###############################################################
# GUI TERMINAL MODE
###############################################################

TERM_EMU=""
if command -v gnome-terminal >/dev/null 2>&1; then
  TERM_EMU="gnome-terminal"
elif command -v xterm >/dev/null 2>&1; then
  TERM_EMU="xterm"
elif command -v konsole >/dev/null 2>&1; then
  TERM_EMU="konsole"
else
  echo "[ERROR] No supported terminal emulator found. Install one or use --tmux."
  exit 1
fi

open_terminal_cmd() {
  local cmd="$1"
  if [[ "$TERM_EMU" == "gnome-terminal" ]]; then
    gnome-terminal -- bash -lc "$cmd; echo; exec bash"
  elif [[ "$TERM_EMU" == "xterm" ]]; then
    xterm -e bash -lc "$cmd; echo; bash"
  elif [[ "$TERM_EMU" == "konsole" ]]; then
    konsole -e bash -lc "$cmd; echo; bash"
  fi
}

echo "[INFO] Launching CARLA server..."
open_terminal_cmd "cd \"${CARLA_ROOT}\" && nohup \"${CARLA_BIN}\" > /dev/null 2>&1 & echo '[INFO] CARLA launched in background'; bash"

# Wait for CARLA
echo "[INFO] Waiting for CARLA to become ready on ${CARLA_HOST}:${CARLA_PORT}..."
MAX_WAIT=120
COUNT=0
until timeout 1 bash -c "echo > /dev/tcp/${CARLA_HOST}/${CARLA_PORT}" >/dev/null 2>&1; do
  sleep 1
  printf "."
  COUNT=$((COUNT + 1))
  if [[ "$COUNT" -ge "$MAX_WAIT" ]]; then
    echo ""
    echo "[ERROR] Timed out waiting for CARLA to start."
    exit 1
  fi
done
echo ""
echo "[OK] CARLA is ready."

echo "[INFO] Launching interactive scenario runner..."
open_terminal_cmd "cd \"$(pwd)\" && ${PYTHON} run_interactive.py"
sleep 2

echo "[INFO] Launching risk monitor..."
open_terminal_cmd "cd \"$(pwd)\" && ${PYTHON} -m risk.risk_monitor --state \"${STATE_FILE}\""
sleep 1

# Attacker terminal: wait for state file then prompt the user to press Enter before starting remote_launcher
ATTACKER_CMD="cd \"$(pwd)\"; echo '[INFO] Attacker terminal waiting for scenario state file: ${STATE_FILE}'; while [ ! -f \"${STATE_FILE}\" ]; do printf '.'; sleep 1; done; echo ''; echo '[INFO] State file detected.'; read -p \"Press Enter to launch attack...\" dummy; echo '[INFO] Launching attack launcher'; ${PYTHON} -m attacks.remote_launcher --state \"${STATE_FILE}\"; echo '[INFO] attack launcher exited'; bash"
echo "[INFO] Launching attacker terminal (it will wait for the scenario state file and prompt before launching)..."
open_terminal_cmd "${ATTACKER_CMD}"

echo ""
echo "[OK] All components started (attacker will launch after you press Enter in attacker pane)."
echo "[INFO] To stop tmux session (if used): tmux kill-session -t ${TMUX_SESSION}"
