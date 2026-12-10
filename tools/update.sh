#!/usr/bin/env bash
# Pull the latest project code from GitHub. Run from anywhere:
#     bash ~/doom-lego-mario/tools/update.sh
# First time only, clone the repo instead:
#     cd ~ && git clone https://github.com/TheBrokenBlock/doom-lego-mario.git
set -e
cd "$(dirname "$0")/.."
echo "Updating $(pwd) from GitHub..."
git pull
echo "Done. The relay files are current."
