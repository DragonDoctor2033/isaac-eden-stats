"""Dev only: builds data/eden_data.json (everything the portable tool needs) from isaac-seed-inspector's
eden.py tables + the game's extracted items.xml + the exe's RNG shift table. Run: python -I tools/make_data.py"""
import json
import os
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import edencore_dev as edencore  # noqa: E402

eden = edencore.eden
d = eden.data()
xml = {}
for el in ET.parse(os.path.join(eden.RES, 'items.xml')).getroot():
    if el.tag in ('passive', 'active', 'familiar'):
        xml[int(el.get('id'))] = el
coll = {}
for i, c in d.coll.items():
    el = xml[i]
    coll[i] = dict(name=c['name'], type=c['type'], elig=d.elig[i], q0=d.q0[i],
                   maxhearts=int(el.get('maxhearts') or 0), soulhearts=int(el.get('soulhearts') or 0),
                   blackhearts=int(el.get('blackhearts') or 0), passivecache=el.get('passivecache') == 'true',
                   maxcharges=int(el.get('maxcharges') or 0),
                   initcharge=int(el.get('initcharge')) if el.get('initcharge') else None,
                   coins=int(el.get('coins') or 0), bombs=int(el.get('bombs') or 0),
                   keys=int(el.get('keys') or 0))
out = dict(game_version='1.9.7.20', shifts=[list(t) for t in edencore._find_shifts()],
           n_coll=d.n_coll, n_trink=d.n_trink, trink_ok=list(d.trink_ok), coll=coll)
with open(os.path.join(ROOT, 'data', 'eden_data.json'), 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
print('collectibles', len(coll), 'n_coll', d.n_coll, 'n_trink', d.n_trink)
