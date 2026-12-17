## The program

    invroll STOCK_FILE [--by warehouse|sku] [--out FILE]

- Record lines look like `WAREHOUSE|SKU|QTY|UNIT_COST`. `QTY` is an integer;
  `UNIT_COST` is a decimal number with up to 4 decimal places. The file may
  contain comment lines and blank lines.
- It writes a JSON summary (default `rollup.json`, or `--out`) and prints one
  line on stdout.
- Grouping rules, number formatting, JSON layout, ordering and error handling
  are what you have to discover.
