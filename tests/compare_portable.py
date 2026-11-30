"""Portable edencore vs isaac-seed-inspector eden.py (via edencore_dev) on many seeds."""
import os
import random
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import edencore  # noqa: E402
import edencore_dev  # noqa: E402
ref = edencore_dev.eden
rnd = random.Random(1)
seeds = list(range(1, 2001)) + [rnd.getrandbits(32) or 1 for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 100000)]
bad = 0
for s in seeds:
    a = edencore.eden_start(s)
    b = ref.eden_start(s)
    if (a['active'], a['passive'], a['trinket'], a['red_hearts'], a['soul_hearts'], a['stats']) != \
       (b['active'], b['passive'], b['trinket'] or 0, b['red_hearts'], b['soul_hearts'], b['stats']) or \
       a['seed_str'] != b['seed_str']:
        bad += 1
        if bad < 5:
            print('MISMATCH', s, a, b)
print('seeds', len(seeds), 'mismatches', bad)
