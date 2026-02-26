#!/usr/bin/env bash
set -euo pipefail

# macOS setup script
# Installs Python deps, validates Google Chrome, and optionally installs chromedriver.

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This setup script is for macOS." >&2
  echo "Run this project setup from a macOS machine." >&2
  exit 1
fi

command_exists() {
  command -v "$1" >/dev/null 2>&1
}

echo "[1/4] Checking Python 3..."
if ! command_exists python3; then
  echo "Python 3 is not installed or not in PATH."
  echo "Install it from: https://www.python.org/downloads/"
  exit 1
fi

if ! python3 -m pip --version >/dev/null 2>&1; then
  echo "pip is not available for Python 3."
  echo "Try: python3 -m ensurepip --upgrade"
  exit 1
fi

echo "[2/4] Checking Google Chrome..."
if [[ ! -d "/Applications/Google Chrome.app" ]]; then
  echo "Google Chrome is not installed in /Applications."
  echo "Install it from: https://www.google.com/chrome/"
  exit 1
fi

echo "[3/4] Installing Python packages..."
python3 -m pip install --upgrade pip setuptools
python3 -m pip install undetected-chromedriver selenium pyautogui google-generativeai

echo "[4/4] Optional chromedriver install..."
if command_exists brew; then
  if ! brew list --versions chromedriver >/dev/null 2>&1; then
    brew install --cask chromedriver || true
  else
    echo "chromedriver already installed via Homebrew."
  fi
else
  echo "Homebrew not found; skipping chromedriver install."
  echo "If needed, install Homebrew from https://brew.sh and run: brew install --cask chromedriver"
fi

echo
cat <<MSG
Setup complete for macOS.

Next steps:
1. Update config files in /config (especially secrets.py, search.py, questions.py).
2. Run dashboard UI (recommended): python3 ui_dashboard.py
3. Or run bot directly: python3 runAiBot.py

Designed and Developed by Anurag Singh
MSG
