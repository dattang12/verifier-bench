# Example inputs

Each `ex_N/` holds an `input/` folder and `args.json` (the command-line
arguments). There are no expected outputs here: run the legacy program to see
them. For example:

    mkdir -p /tmp/try && cp /app/examples/ex_1/input/* /tmp/try/ && cd /tmp/try
    cat /app/examples/ex_1/args.json        # e.g. ["items.csv", "--title", "Job 1182"]
    legacy-run items.csv --title "Job 1182"

These are starting points only. The hidden tests use different inputs.
