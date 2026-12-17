# Reimplement `invoicefmt` in Python

A legacy command-line program, `invoicefmt`, is being retired. Its source code is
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

    invoicefmt ITEMS_CSV [--out FILE] [--title TEXT]

- `ITEMS_CSV` is a CSV file whose header is `sku,description,qty,unit_price`.
  `qty` is an integer and may be negative. `unit_price` is a decimal number
  with up to 4 decimal places.
- It writes a fixed-width invoice text file (default name `invoice.txt`, or
  the name given with `--out`) and prints a one-line summary on stdout.
- The exact layout, ordering, rounding, number formatting, tax handling and
  error handling are what you have to discover.

## Areas the hidden cases exercise

Besides ordinary well-formed inputs, the hidden cases include:

- Rows that tie under the program's ordering
- Line amounts that fall exactly on half a cent
- Negative quantities
- Malformed CSV rows (wrong field count, non-numeric qty or price)
- Descriptions longer than the description column
- Large amounts (four or more integer digits)
- A file with the header and no item rows
- The --title option

This list says where the hidden inputs push, not what the right answers
are. Use `legacy-run` to find out.
