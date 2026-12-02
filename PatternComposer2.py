#!/usr/bin/env python3
"""PatternComposer 2 - seamless PNG / SVG patterns from a folder of motifs.

Usage:
    python PatternComposer2.py D:\\motifs\\nordic_flora
    python PatternComposer2.py D:\\motifs\\nordic_flora --port 8762

The program itself lives in the patterncomposer/ package next to this file.
"""

from patterncomposer.cli import main

if __name__ == '__main__':
    main()
