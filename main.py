#!/usr/bin/env python3
"""
main.py — thin bootstrap only.

The ~3000-line monolith that used to live here is preserved untouched
at `legacy/main.py` (still the actual generation backend under the
hood — see ai/generator.py). This file's only job is to hand off to
app.py's composition root.
"""
from app import main

if __name__ == "__main__":
    main()
