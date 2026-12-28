#!/bin/sh
set -eu

# Node 26 ships with npm 11. Use the same CLI for all CI jobs.
manager=$(node -p 'require("./package.json").packageManager')
npm install --global --ignore-scripts --no-audit --no-fund "$manager"
test "npm@$(npm --version)" = "$manager"
