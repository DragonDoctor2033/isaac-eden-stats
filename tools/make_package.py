"""Builds dist/eden-stats/ (+ dist/eden-stats.zip): the plain-Python version to give to someone else."""
import os
import shutil
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'dist', 'eden-stats')
FILES = ['eden_stats.py', 'edencore.py', 'rand_et_missingno.py', 'rand_zodiac_purity.py', 'rand_trinkets.py', 'item_images.py', 'rand_curses.py', 'data/eden_data.json', 'research/item_stats.json', 'research/trinket_stats.json']
if os.path.isdir(OUT):
    shutil.rmtree(OUT)
for f in FILES:
    os.makedirs(os.path.dirname(os.path.join(OUT, f)), exist_ok=True)
    shutil.copy2(os.path.join(ROOT, f), os.path.join(OUT, f))
for f in ('eden-stats.bat', 'README.txt'):
    shutil.copy2(os.path.join(ROOT, 'package', f), os.path.join(OUT, f))
z = os.path.join(ROOT, 'dist', 'eden-stats.zip')
with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
    for base, _dirs, files in os.walk(OUT):
        for f in files:
            p = os.path.join(base, f)
            zf.write(p, os.path.join('eden-stats', os.path.relpath(p, OUT)))
print('ok:', OUT, z)
