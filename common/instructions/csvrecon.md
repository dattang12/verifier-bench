## The program

    csvrecon LEFT_CSV RIGHT_CSV [--key COL] [--amount COL]

- Both files are CSV with a header row. The key column defaults to `id` and
  the amount column to `amount`; other columns may be present.
- It writes reconciliation files into the working directory (some of
  `matched.csv`, `diffs.csv`, `only_left.csv`, `only_right.csv`), prints a
  summary line, and reports through its exit code whether everything
  reconciled.
- Key matching, amount comparison, ordering, CSV formatting, and which files
  get written are what you have to discover.
