## The program

    invoicefmt ITEMS_CSV [--out FILE] [--title TEXT]

- `ITEMS_CSV` is a CSV file whose header is `sku,description,qty,unit_price`.
  `qty` is an integer and may be negative. `unit_price` is a decimal number
  with up to 4 decimal places.
- It writes a fixed-width invoice text file (default name `invoice.txt`, or
  the name given with `--out`) and prints a one-line summary on stdout.
- The exact layout, ordering, rounding, number formatting, tax handling and
  error handling are what you have to discover.
