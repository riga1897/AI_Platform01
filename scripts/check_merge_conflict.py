#!/usr/bin/env python3
import sys

MARKERS = ["<" * 7, "=" * 7, ">" * 7]

found = False
for path in sys.argv[1:]:
    try:
        with open(path) as f:
            text = f.read()
    except OSError:
        continue
    for marker in MARKERS:
        if marker in text:
            print(f"{path}: merge conflict marker '{marker}' found")
            found = True
            break

sys.exit(1 if found else 0)
