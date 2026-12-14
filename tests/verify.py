"""Checks: (1) the hand-kept Google Sheet (CSV export in tests/) against computed Speed/Damage/Tears/Health;
(2) every Eden run in the inspector's ground-truth logs (v1.9.7.17) against the items the game logged.
    python -I tests/verify.py"""
import csv
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding='utf-8')
import eden_stats as es  # noqa: E402

n = ok_stats = ok_hp = 0
SHEET = os.path.join(HERE, 'sheet_2026-11-30.csv')     # author's private sheet export, not in the repo
for row in (csv.reader(open(SHEET, encoding='utf-8')) if os.path.exists(SHEET) else []):
    if not row[1] or row[1].startswith('Seed') or not row[5]:
        continue
    r = es.compute(row[1], difficulty=1)   # the sheet's runs were on Hard (floor-1 curses: 59/59 vs 55/59)
    sheet = tuple(float(row[i]) for i in (5, 6, 7))
    calc = (r['speed'], r['damage'], r['tears'])
    n += 1
    good = all(abs(a - b) < 1e-6 for a, b in zip(sheet, calc))
    ok_stats += good
    hp = row[2] == r['health']
    ok_hp += hp
    if not good or not hp:
        print('%s sheet %s %s | calc %s %s | %s' % (row[1], row[2], sheet, r['health'], calc, '; '.join(r['notes'])))
print('sheet: %d rows, speed/damage/tears exact %d, health exact %d' % (n, ok_stats, ok_hp))

runs = ok = 0
for f in sorted(glob.glob(r'D:/Tools/isaac-seed-inspector/groundtruth/*.txt')):
    w = es.Watcher(None)
    rows = []
    w.finish = (lambda w=w: rows.append(w.run) or setattr(w, 'run', None))
    for line in open(f, encoding='utf-8', errors='replace'):
        w.line(line)
    w.finish()
    for r in rows:
        if r and r['char'] in es.EDEN_TYPES:
            runs += 1
            good, msg = es.check_against_log(es.compute(r['seed']), r['coll'], r['trink'])
            ok += good
            if not good:
                print(os.path.basename(f), r['seed'], msg)
print('ground-truth logs: %d Eden runs, items/trinket match %d' % (runs, ok))
