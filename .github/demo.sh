#!/usr/bin/env bash
# Make a small repository with one change that has a bug, to try `provenbugs review` on it.
# demo.sh <folder> [task] [bad or good]
set -euo pipefail

task=$PWD/tasks/${2:-01-last-page}
version=${3:-bad}
mkdir -p "$1/src/shop"
cd "$1"
git init -q -b main
git config user.name demo
git config user.email demo@example.org
touch src/shop/__init__.py
cp "$task"/before/*.py src/shop/
git add .
git commit -qm "Start"
git switch -qc topic
cp "$task/$version"/*.py src/shop/
sed -n 's/^title = "\(.*\)"$/\1/p; s/^description = "\(.*\)"$/\n\1/p' "$task/task.toml" |
  git commit -qaF -
