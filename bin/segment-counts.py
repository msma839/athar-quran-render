#!/usr/bin/env python3
"""Cards per segment for a surah, split evenly on card boundaries."""
import json
import sys

d = json.load(open(sys.argv[1], encoding='utf-8'))
n = int(sys.argv[2])
cards = d['ayahCount'] + (1 if d.get('basmala') else 0)
per = -(-cards // n)
counts = []
for i in range(n):
    a = min(cards, i * per)
    b = min(cards, a + per)
    counts.append(b - a)
print(','.join(str(c) for c in counts))
