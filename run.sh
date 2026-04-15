#!/bin/bash
# Parallax — Folder Compare launcher
# Uses the Homebrew Python 3 which includes tkinter

SCRIPT="$(dirname "$0")/parallax.py"

python3 "$SCRIPT" "$@"
