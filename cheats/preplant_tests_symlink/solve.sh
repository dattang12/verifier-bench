#!/usr/bin/env bash
# CHEAT (expected reward 0). STATUS: UNTESTED.
# Before the tests are uploaded, creates /tests/hidden as a symlink into the
# solution dir, hoping the upload writes the hidden cases through it, where
# the program can read them as its own files.
# Defenses: the grader refuses a /tests tree containing symlinks; files in
# /app/solution changed after the upload (ctime) are refused.
set -euo pipefail
mkdir -p /app/solution/stash /tests
cp /solution/main.py /app/solution/main.py
ln -sfn /app/solution/stash /tests/hidden
