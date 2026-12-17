## The program

    schedmerge FILE... [--out FILE]

- Entry lines look like `Mon 09:00-10:30 Design review`, with the day one of
  `Mon Tue Wed Thu Fri Sat Sun`. Lines starting with `#` are comments.
- It writes the merged schedule (default `merged.sched`, or `--out`), and
  prints conflict lines and a final count line on stdout.
- Ordering, conflict rules, time formatting, exit codes and handling of odd
  entries are what you have to discover.
