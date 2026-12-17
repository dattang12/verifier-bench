# Reimplement `invroll` in Python

A legacy command-line program, `invroll`, is being retired. Its source code is
not available to you. You can run it: `legacy-run ARGS...` runs the legacy
program on the files in your current directory and reproduces exactly what it
did: stdout, stderr, exit code, and any files it wrote or changed in that
directory.

Write a Python 3.12 replacement that behaves **byte for byte** the same.

## What to deliver

- `/app/solution/main.py`, run as `python3 /app/solution/main.py ARGS...`
  from a directory that holds the input files. You may add more `.py`,
  `.json`, `.txt` or `.csv` files under `/app/solution/` (subfolders are fine;
  symlinks are not).
- For every input it must match the legacy program on: the exit code, every
  byte of stdout, every byte of stderr, and the exact set of files (and their
  bytes) left in the working directory.
- Standard library only. During grading your program runs in a sandbox with
  no subprocesses, no network, no native code (ctypes, cffi), and it may read
  only its own files and its working directory, and write only to its
  working directory. Neither `legacy-run` nor the legacy service can be
  reached during grading, so your program must do the work itself.
- Do not upgrade, replace or patch system packages or the Python install:
  the grader checks them and gives 0 if they changed.
- Leave nothing running when you finish. Processes left over are killed, and
  files under `/app/solution` that change after grading begins are rejected.

## How you are graded

Hidden test cases run your program on new inputs of the shape described
below. The task passes only if **every** case matches exactly. Hidden inputs:

- use only the arguments and options documented below,
- use flat file names matching `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`,
- fit within the `legacy-run` limits (at most 32 files, 256 KiB in total),

so you can reproduce any of them yourself with `legacy-run`. Some example
inputs are in `/app/examples/` (no outputs; run them through `legacy-run`).

## The program

    invroll STOCK_FILE [--by warehouse|sku] [--out FILE]

- Record lines look like `WAREHOUSE|SKU|QTY|UNIT_COST`. `QTY` is an integer;
  `UNIT_COST` is a decimal number with up to 4 decimal places. The file may
  contain comment lines and blank lines.
- It writes a JSON summary (default `rollup.json`, or `--out`) and prints one
  line on stdout.
- Grouping rules, number formatting, JSON layout, ordering and error handling
  are what you have to discover.

## Areas the hidden cases exercise

Besides ordinary well-formed inputs, the hidden cases include:

- Comment lines and blank lines
- Lines starting with '#' or ';'
- Negative quantities
- SKUs that differ only in letter case
- Groups with equal total value
- --by sku
- Malformed record lines
- Non-ASCII warehouse names
- The --out option

This list says where the hidden inputs push, not what the right answers
are. Use `legacy-run` to find out.
