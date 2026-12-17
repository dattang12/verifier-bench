#!/usr/bin/env python3
"""Oracle solution: runs the reference program itself. STATUS: UNTESTED.

The oracle is the one place outside the legacy container where the reference
code exists. It lives in solution/, which the agent never sees.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from legacy_ref import cli  # noqa: E402

with open(os.path.join(HERE, "config.json"), encoding="utf-8") as fh:
    CFG = json.load(fh)

sys.exit(cli.main(CFG["program"], CFG["switches"], sys.argv[1:]))
