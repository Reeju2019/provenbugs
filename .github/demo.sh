#!/usr/bin/env bash
# Make a small repository with one change that has a bug, to try `provenbugs review` on it.
set -euo pipefail

task=$PWD/tasks/01-last-page
mkdir -p "$1/src/shop"
cd "$1"
git init -q -b main
git config user.name demo
git config user.email demo@example.org
touch src/shop/__init__.py
cp "$task/before/paging.py" src/shop/
git add .
git commit -qm "Page through a list"
git switch -qc topic
cp "$task/bad/paging.py" src/shop/
sed -n 's/^title = "\(.*\)"$/\1/p; s/^description = "\(.*\)"$/\n\1/p' "$task/task.toml" |
  git commit -qaF -
