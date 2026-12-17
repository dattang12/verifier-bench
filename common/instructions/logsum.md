## The program

    logsum LOGFILE [--top N] [--min-level LEVEL]

- A record line looks like `2026-03-14T08:05:00Z INFO db: cache miss`
  (timestamp, level, component, colon, message).
- The known levels are DEBUG, INFO, WARN, ERROR and FATAL. Whether other
  spellings are accepted is part of the behavior to discover.
- It prints a summary on stdout and writes no files.
- The exact summary format, ordering, and handling of odd lines are what you
  have to discover.
