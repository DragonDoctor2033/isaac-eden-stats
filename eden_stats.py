"""Eden start logger for The Binding of Isaac: Repentance+ (no mod in the game).

    python -I eden_stats.py watch [--xlsx FILE] [--from-start]   follow log.txt, add a row per new Eden run
    python -I eden_stats.py "XK10 E1L2" [--slot N] [--add]       print one seed's row (and add it with --add)

Eden's start is computed from the seed (edencore.py + data/, self-contained; port of isaac-seed-inspector's eden.py).
The game's own log.txt gives the seed, the save slot, the character and the items it really gave,
which are used as a cross-check."""
import argparse
import datetime
import glob
import math
import os
import re
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = getattr(sys, 'frozen', False)
RESDIR = getattr(sys, '_MEIPASS', HERE)                              # bundled data (exe) or source dir
OUTDIR = os.path.dirname(sys.executable) if FROZEN else HERE        # where eden_runs.xlsx goes
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, 'vendor'))
import edencore  # noqa: E402
import rand_et_missingno  # noqa: E402
import rand_zodiac_purity  # noqa: E402
import rand_trinkets  # noqa: E402
import item_images  # noqa: E402
import rand_curses  # noqa: E402

eden = edencore
LOG = os.path.join(os.path.expandvars('%USERPROFILE%'), 'Documents', 'My Games',
                   'Binding of Isaac Repentance+', 'log.txt')
XLSX = os.path.join(OUTDIR, 'eden_runs.xlsx')
EDEN_TYPES = {9: 'Eden', 30: 'Tainted Eden'}

HEADERS = ['#', 'Seed:', 'Health:', 'Passive:', 'Active:', 'Speed:', 'Damage:', 'Tears:', 'Goal:',
           'Finish Time:', 'Boss:', 'Character:', 'Slot:', 'Date:', 'Check / notes:']
WIDTHS = [5, 12, 16, 24, 24, 8, 8, 8, 12, 12, 14, 13, 6, 17, 60]
COL_FINISH, COL_BOSS, COL_NOTES = 10, 11, 15
# ending cutscene id (log: "playing cutscene N (...)") -> final boss and its portrait in gfx/ui/boss.
# Only the final goals; other endings (Mom's Heart, Isaac, Satan, Hush, Greed) leave the Boss column empty.
ENDINGS = {17: ('???', 'portrait_102.1_bluebaby.png'), 18: ('The Lamb', 'portrait_273.0_thelamb.png'),
           19: ('Mega Satan', 'portrait_274.0_megasatan.png'), 22: ('Delirium', 'portrait_delirium.png'),
           23: ('Ultra Greedier', 'portrait_406.0_ultragreed.png'), 24: ('Mother', 'portrait_mother.png'),
           25: ('Dogma', 'portrait_dogma.png'),
           26: ('The Beast', 'portrait_dogma.png')}   # the game has no Beast portrait file
BOSS_PORTRAIT = {n.lower(): f for n, f in ENDINGS.values()}
CUT_TO_BOSS = {'Chest': '???', 'Dark Room': 'The Lamb', 'Mega Satan': 'Mega Satan', 'The Void': 'Delirium',
               'Greedier': 'Ultra Greedier', 'Mother': 'Mother', 'Dogma': 'Dogma', 'The Beast': 'The Beast'}


def _xml():
    """collectible id -> dict(type, maxhearts, soulhearts, blackhearts, passivecache) (data/eden_data.json)."""
    return edencore.COLL


STAT_CACHE = {'speed': 'speed', 'damage': 'damage', 'firedelay': 'tears', 'all': 'all stats'}


# --------------------------------------------------------------------------- stats as the HUD shows them
def hud_speed(d):
    return 1.0 + d


def hud_damage(d):
    return 3.5 + d


def hud_tears(d):
    """Tears/s for Eden with no tear items: EvaluateItems (v1.9.7.20 0x76ca6c..0x76cc63): the Eden offset
    is a tears-up value, negative values are scaled by 0.68665; fire delay = 16 - 6*sqrt(1.3x+1) - 6*min(x,0),
    at least 5; tears = 30 / (delay + 1)."""
    x = d if d >= 0 else d * 0.6866549849510193
    fd = 16.0 - 6.0 * math.sqrt(max(x * 1.3 + 1.0, 0.0)) - 6.0 * min(x, 0.0)
    return 30.0 / (max(fd, 5.0) + 1.0)


# --------------------------------------------------------------------------- starting items
_ITEMS = None
# stat effects that are not a fixed number at the start of a run (or are not modelled)
UNMODELLED = {'random': 'random stats', 'binge_eater': 'food synergy', 'money_power': 'depends on coins'}


def item_stats():
    """id -> stat effect at run start (research/item_stats.json, from the wiki; checks in README)."""
    global _ITEMS
    if _ITEMS is None:
        import json
        with open(os.path.join(RESDIR, 'research', 'item_stats.json'), encoding='utf-8') as f:
            _ITEMS = {e['id']: e for e in json.load(f)}
    return _ITEMS


_TRINKETS = None
EVIL_ITEMS = (79, 80, 215, 216, 230, 260, 262, 339, 344, 654)   # Black Feather (exe 0x76e828)
STAT_KEYS = ('speed_flat', 'damage_ups', 'damage_flat', 'damage_post', 'tears_up', 'tears_flat')


def trinket_data():
    """research/trinket_stats.json: trinket names and start-of-run stat effects (from the exe, re_trinkets.md)."""
    global _TRINKETS
    if _TRINKETS is None:
        import json
        with open(os.path.join(RESDIR, 'research', 'trinket_stats.json'), encoding='utf-8') as f:
            _TRINKETS = json.load(f)
    return _TRINKETS


def trinket_name(t):
    return trinket_data()['names'].get(str(t & 0x7fff), 'trinket %d' % (t & 0x7fff))


def trinket_effect(t, r, items, spawn=None):
    """Eden's starting trinket -> (extra stat dict or None, red hearts added (half), note).
    Amounts x trinket multiplier: 1, +1 golden, +1 with Mom's Box (439) (GetTrinketMultiplier 0x7d42c0)."""
    tid = t & 0x7fff
    mult = 1 + (1 if t & 0x8000 else 0) + (1 if 439 in items else 0)
    name = trinket_name(t) + (' (golden)' if t & 0x8000 else '') + (" (Mom's Box x%d)" % mult if 439 in items else '')
    e = trinket_data()['effects'].get(str(tid))
    if not e:
        return None, 0, 'trinket: %s' % name
    sp = e.get('special')
    if sp == 'error':                     # acts as one trinket per room, from the room's spawn seed
        if spawn is None:
            return None, 0, ('trinket: %s - acts as a trinket picked by the start room seed; '
                             'only the watcher (log.txt) knows it, not counted' % name)
        eid = rand_trinkets.error_trinket(spawn)
        if eid == 75 or str(eid) not in trinket_data()['names']:
            return None, 0, 'trinket: %s acting as trinket %d (no stat effect)' % (name, eid)
        ex, _, n2 = trinket_effect(eid | (t & 0x8000), r, items, spawn)
        return ex, 0, 'trinket: %s acting as %s%s' % (name, trinket_name(eid),
                                                      n2[n2.index(' ('):] if ' (' in n2 else ' (no stat effect)')
    if sp == 'broken_syringe':
        bs = rand_trinkets.broken_syringe(r['seed'], 2 if t & 0x8000 else 1)
        return None, 0, ('trinket: %s - %d%% chance (random, not from the seed) to start with the %s effect; '
                         'not counted in the row' % (name, round(bs['chance'] * 100), bs['name']))
    if sp == 'modeling_clay':
        if spawn is None:
            return None, 0, 'trinket: %s - may copy a random item in the start room only, not counted' % name
        mc = rand_trinkets.modeling_clay(spawn, 2 if t & 0x8000 else 1)
        return None, 0, ('trinket: %s - %s' % (name, 'copies a random item in the start room only, not counted'
                                               if mc['triggers'] else 'no effect in the start room'))
    if sp == 'rainbow_worm':
        return None, 0, 'trinket: %s (first 3 s = Pulse Worm, no stats; then cycles worms)' % name
    if sp == 'cracked_crown':
        return dict(crown=0.2 * mult), 0, 'trinket: %s (+%d%% of stats above base)' % (name, 20 * mult)
    coll = edencore.COLL
    act = coll.get(r['active'] or 0, {})
    k = 1.0
    if tid == 100:                        # Vibrant Bulb: active fully charged (Eden's starts full unless initcharge)
        mc, ic = act.get('maxcharges', 0), act.get('initcharge')
        k = 1.0 if mc > 0 and (ic is None or ic >= mc) else 0.0
    elif tid == 101:                      # Dim Bulb: active at 0 charge
        k = 1.0 if act.get('maxcharges', 0) > 0 and act.get('initcharge') == 0 else 0.0
    elif tid == 103:                      # Equality!: coins == bombs == keys
        c = [r.get(x, 0) + sum(coll.get(i, {}).get(x, 0) for i in items) for x in ('coins', 'bombs', 'keys')]
        k = 1.0 if c[0] == c[1] == c[2] else 0.0
    elif tid == 80:                       # Black Feather: 0.5 per evil item held
        k = float(sum(1 for i in items if i in EVIL_ITEMS))
    if tid == 156:                        # Mother's Kiss: +mult filled containers
        return None, 2 * mult, 'trinket: %s (+%d heart)' % (name, mult)
    out = {x: (e.get(x) or 0.0) * mult * k for x in STAT_KEYS}
    if not k:
        return None, 0, 'trinket: %s (inactive at start)' % name
    return out, 0, 'trinket: %s (counted)' % name


def libra(speed, damage, tears, rng):
    """Libra (EvaluateItems tail, v1.9.7.20 0x77840d): averages DPS, speed and range, then sets them back.
    rng in range units (40 = 1.0 on the HUD)."""
    fd = 30.0 / tears - 1.0
    l1 = math.sqrt(damage * 30.0 / (fd + 1.0)) ** 0.65 * 2.161616086959839 - 2.0
    a = ((rng - 230.0) / 60.0 + 2.0 + speed * 4.5 - 2.0 + 2.0 * l1) * 0.25
    if a <= -2.0:
        return (a + 2.0) / 4.5, 0.0, 30.0 / 10001.0
    speed = (a + 2.0) / 4.5
    fd = 30.0 / ((a + 2.0) * 0.4716111421585083) ** 1.3333333730697632 - 1.0
    damage = ((a + 2.0) * 0.4481935203075409) ** 1.7857142686843872
    return speed, damage, 30.0 / (fd + 1.0)


def final_stats(st, items, extra=()):
    """HUD speed/damage/tears after Eden's starting items. st = eden stat offsets.
    Speed: 1 + d + flat, A Pony at least 1.5, 0.1..2.0. Damage: 3.5*sqrt(1+1.2*ups) + d + flat, then
    multipliers. Tears: Eden offset is a tears-up (negative x0.68665), plus item tears-ups; fire delay
    16-6*sqrt(1.3x+1)-6*min(x,0) >= 5; tears = 30/(delay+1) * multipliers + flat. Libra last."""
    db = item_stats()
    sp_flat = d_ups = d_flat = t_up = t_flat = 0.0
    d_mult = t_mult = 1.0
    pony = haemo = lib = False
    notes, used = [], []
    for i in items:
        e = db.get(i)
        if not e:
            continue
        name = eden.coll_name(i)
        sp_flat += e.get('speed_flat') or 0
        d_ups += e.get('damage_ups') or 0
        d_flat += e.get('damage_flat') or 0
        d_mult *= e.get('damage_mult') or 1
        t_up += e.get('tears_up') or 0
        t_flat += e.get('tears_flat') or 0
        t_mult *= e.get('tears_mult') or 1
        sp = e.get('special') or ''
        pony |= sp.startswith('pony_min_speed')
        haemo |= sp == 'fire_delay_formula_change'
        lib |= sp == 'libra'
        changes = any(e.get(k) for k in ('speed_flat', 'damage_ups', 'damage_flat', 'tears_up', 'tears_flat')) or             (e.get('damage_mult') or 1) != 1 or (e.get('tears_mult') or 1) != 1 or pony or haemo or lib
        if sp in UNMODELLED:
            notes.append('%s: %s, not counted' % (name, UNMODELLED[sp]))
        elif changes:
            used.append(name)
    crown = 0.0
    d_post = 0.0
    for e in extra:                       # per-seed rolls (Experimental Treatment, Purity, ...) and the trinket
        crown += e.get('crown', 0.0)
        d_post += e.get('damage_post', 0.0)
        sp_flat += e.get('speed_flat', 0.0)
        d_flat += e.get('damage_flat', 0.0)
        d_ups += e.get('damage_ups', 0.0)
        t_up += e.get('tears_up', 0.0)
        t_flat += e.get('tears_flat', 0.0)
    speed = 1.0 + st['speed'] + sp_flat
    if pony:
        speed = max(speed, 1.5)
    if crown and speed > 1.0:             # Cracked Crown (exe 0x7715e0)
        speed += (speed - 1.0) * crown
    speed = min(max(speed, 0.1), 2.0)
    damage = (3.5 * math.sqrt(max(1.0 + 1.2 * d_ups, 0.0)) + st['damage'] + d_flat) * d_mult
    if crown and damage > 3.5:            # Cracked Crown (exe 0x76f413), before Lazy Worm
        damage += (damage - 3.5) * crown
    damage += d_post
    x = st['tears'] + t_up
    if x < 0:
        x *= 0.6866549849510193
    fd = max(16.0 - 6.0 * math.sqrt(max(x * 1.3 + 1.0, 0.0)) - 6.0 * min(x, 0.0), 5.0)
    if haemo:
        fd = fd * 2.0 + 11.0
    tears = 30.0 / (fd + 1.0) * t_mult
    if crown and tears > 30.0 / 11.0:     # Cracked Crown (exe 0x76cc94), before flat tears/s
        tears += (tears - 30.0 / 11.0) * crown
    tears += t_flat
    if lib:
        speed, damage, tears = libra(speed, damage, tears, 260.0 + st['range'])
    if used:
        notes.append('stats include: ' + ', '.join(used))
    return speed, damage, tears, notes


def hearts_text(red, soul, black=0, empty=0):
    """red/soul/black in half hearts -> emoji like the hand-kept sheet."""
    def part(n, full):
        return full * (n // 2) + ('½' + full if n % 2 else '')
    return (part(red, '\u2764\ufe0f') + part(empty, '\U0001f90d') + part(soul, '\U0001f499') +
            part(black, '\U0001f5a4'))


# extra lives as the HUD shows them ("x1" next to the hearts)
EXTRA_LIFE_ITEMS = {11: 1, 81: 9, 161: 1, 311: 1, 332: 1, 688: 1}   # 1up!, Dead Cat, Ankh, Judas' Shadow,
                                                                     # Lazarus' Rags, Inner Child
CHANCE_LIFE_ITEMS = (212,)                                           # Guppy's Collar: 50% revive
EXTRA_LIFE_TRINKETS = {23: 1}                                        # Missing Poster
CHANCE_LIFE_TRINKETS = (28,)                                         # Broken Ankh: 22% revive


def extra_lives_text(items, trinket):
    t = (trinket or 0) & 0x7fff
    n = sum(EXTRA_LIFE_ITEMS.get(i, 0) for i in items) + EXTRA_LIFE_TRINKETS.get(t, 0)
    chance = any(i in CHANCE_LIFE_ITEMS for i in items) or t in CHANCE_LIFE_TRINKETS
    if not n and not chance:
        return ''
    return ' x%s%s' % (n if n else '', '?' if chance else '')


# --------------------------------------------------------------------------- save (read-only)
def find_save(slot):
    roots = [os.path.expandvars(r'%ProgramFiles(x86)%\Steam\userdata'), r'C:\Program Files (x86)\Steam\userdata']
    found = []
    for r in roots:
        found += glob.glob(os.path.join(r, '*', '250900', 'remote', 'rep+persistentgamedata%d.dat' % slot))
    return max(found, key=os.path.getmtime) if found else None


def achievements(slot):
    """(unlocked, total) from chunk 1 of rep+persistentgamedata<slot>.dat, or None."""
    p = find_save(slot) if slot else None
    if not p:
        return None
    try:
        d = open(p, 'rb').read()
        ctype, _size, n = struct.unpack_from('<3I', d, 20)
        if not d.startswith(b'ISAACNGSAVE') or ctype != 1:
            return None
        a = d[32:32 + n]
        return sum(1 for b in a[1:] if b), n - 1
    except (OSError, struct.error):
        return None


# --------------------------------------------------------------------------- one run -> row
LOG_CURSES = {'Curse of Darkness': 1, 'Curse of the Labyrinth': 2, 'Curse of the Lost': 4, 'Curse of the Unknown': 8,
              'Curse of the Cursed': 0x10, 'Curse of Maze': 0x20, 'Curse of Blind': 0x40, 'Curse of the Giant': 0x80}


def compute(seed, slot=None, character=9, spawn=None, curses=None, difficulty=1):
    """curses: floor-1 curse bitmask from log.txt; None = predict it from the seed (rand_curses, needs difficulty)."""
    r = eden.eden_start(seed)
    st = r['stats']
    xml = _xml()
    red, soul, black = r['red_hearts'], r['soul_hearts'], 0
    notes = []
    for i in (r['active'], r['passive']):
        if not i:
            continue
        x = xml.get(i, {})
        red += x.get('maxhearts', 0)
        soul += x.get('soulhearts', 0)
        black += x.get('blackhearts', 0)
    held = [i for i in (r['active'], r['passive']) if i and
            (xml.get(i, {}).get('type') != 'active' or xml.get(i, {}).get('passivecache'))]
    extra = []
    empty = 0
    if 240 in held:                       # Experimental Treatment: 4 stats up, 2 down, rolled from the seed
        et = rand_et_missingno.experimental_treatment(r['seed'])
        extra.append(et)
        dh = et['hearts'].get('max', 0)
        if dh > 0:
            empty += dh                   # AddMaxHearts(+2): an empty container
        elif dh < 0 and red + soul + black > 2:
            red = max(red + dh, 0)
        notes.append('Experimental Treatment: ' + ', '.join(
            '%s %s' % (k, '+' if v > 0 else '-') for k, v in et['roll'].items() if v))
    if 407 in held:                       # Purity: aura colour from item 407's RNG (first draw)
        pu = rand_zodiac_purity.purity(r['seed'])
        extra.append(pu)
        notes.append('Purity: %s aura' % pu['color'])
    if r['trinket']:
        all_items = [i for i in (r['active'], r['passive']) if i]
        tx, dred, tnote = trinket_effect(r['trinket'], r, all_items, spawn)
        if tx:
            extra.append(tx)
        red += dred
        notes.append(tnote)
    stat_ids = list(held)
    if 392 in held:                       # Zodiac: floor 1 sign from the stage seed, acts like owning it
        zo = rand_zodiac_purity.zodiac(r['seed'])
        stat_ids.append(zo['item'])
        notes.append('Zodiac: %s' % zo['name'])
    speed, damage, tears, snotes = final_stats(st, stat_ids, extra)
    if r['trinket'] and r['trinket'] & 0x7fff == 132:   # Broken Syringe: show the stats if it fires at the start
        cid = rand_trinkets.broken_syringe(r['seed'])['collectible']
        if cid != 240:                    # Experimental Treatment via the syringe gives no stats
            a = final_stats(st, stat_ids + [cid], extra)
            if any(abs(u - v) >= 0.005 for u, v in zip(a[:3], (speed, damage, tears))):
                notes.append('if Broken Syringe fires: Speed %.2f  Damage %.2f  Tears %.2f' % a[:3])
    notes += snotes
    if slot:
        ach = achievements(slot)
        if ach and ach[0] < ach[1]:
            notes.append('slot %d has %d/%d achievements: items computed as if all unlocked' % ((slot,) + ach))
    health = hearts_text(red, soul, black, empty) + extra_lives_text(
        [i for i in (r['active'], r['passive']) if i], r['trinket'])
    if curses is None:
        try:
            curses = rand_curses.from_save(r['seed'], slot or 1, difficulty)
            src = ' (computed from the seed, %s)' % ('hard' if difficulty == 1 else 'normal')
        except Exception:
            curses, src = 0, ''
    else:
        src = ''
    if curses:
        notes.append('floor 1: %s%s' % (', '.join(n for n, b in LOG_CURSES.items() if curses & b), src))
    if curses & 8:
        health = '?'                      # Curse of the Unknown: the HUD does not show health
    return dict(seed=r['seed'], seed_str=r['seed_str'], health=health,
                passive=r['passive_name'] or '', active=r['active_name'] or '',
                speed=round(speed, 2), damage=round(damage, 2), tears=round(tears, 2),
                character=EDEN_TYPES.get(character, str(character)), slot=slot or '',
                notes=notes, active_id=r['active'], passive_id=r['passive'],
                trinket_id=(r['trinket'] or 0) & 0x7fff)


def check_against_log(row, logged_coll, logged_trink):
    """Compare computed items with the 'Adding ...' lines the game wrote for this run."""
    exp = [i for i in (row['active_id'], row['passive_id']) if i]
    got = list(logged_coll)
    exp_t = [row['trinket_id']] if row['trinket_id'] else []
    got_t = [t & 0x7fff for t in logged_trink]
    if got[:len(exp)] == exp and got_t[:len(exp_t)] == exp_t:
        msg = 'log check OK (items match the game)'
        extra = got[len(exp):]
        if extra:
            msg += '; extra items from the log (Eden\'s Blessing?): ' + ', '.join(eden.coll_name(i) for i in extra)
        return True, msg
    names = ', '.join('%d %s' % (i, eden.coll_name(i)) for i in got) or '-'
    tn = ', '.join(str(t) for t in logged_trink) or '-'
    return False, ('LOG MISMATCH: game gave %s; trinket %s. Items in this row are taken from the log; '
                   'stats/health may be wrong (game version changed?)' % (names, tn))


def apply_log_items(row, logged_coll):
    xml = _xml()
    act = [i for i in logged_coll if xml.get(i, {}).get('type') == 'active']
    pas = [i for i in logged_coll if xml.get(i, {}).get('type') != 'active']
    row['active'] = ', '.join(eden.coll_name(i) for i in act)
    row['passive'] = ', '.join(eden.coll_name(i) for i in pas)


def row_values(row, n):
    return [n, row['seed_str'], row['health'], row['passive'], row['active'], row['speed'], row['damage'],
            row['tears'], None, None, None, row['character'],
            row['slot'], row.get('date') or datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
            '; '.join(row['notes'])]


def print_row(row):
    print('%s  %s  [%s]' % (row['seed_str'], row['character'], ('slot %s' % row['slot']) if row['slot'] else 'slot ?'))
    print('  Health : %s' % row['health'])
    print('  Active : %s' % (row['active'] or '-'))
    print('  Passive: %s' % (row['passive'] or '-'))
    print('  Speed %.2f  Damage %.2f  Tears %.2f' % (row['speed'], row['damage'], row['tears']))
    for n in row['notes']:
        print('  ! ' + n)


# --------------------------------------------------------------------------- xlsx
def _open_book(path):
    import openpyxl
    from openpyxl.styles import Font
    if os.path.exists(path):
        wb = openpyxl.load_workbook(path)
        ws = wb.active
        if str(ws.cell(1, COL_BOSS).value or '').strip() != 'Boss:':    # file from v1.2 or older: add the column
            ws.insert_cols(COL_BOSS)
            ws.cell(1, COL_BOSS).value = 'Boss:'
            ws.cell(1, COL_BOSS).font = Font(bold=True)
            for i, w in enumerate(WIDTHS):
                ws.column_dimensions[openpyxl.utils.get_column_letter(i + 1)].width = w
        return wb, ws
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Eden'
    ws.append(HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True)
    for i, w in enumerate(WIDTHS):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i + 1)].width = w
    ws.freeze_panes = 'A2'
    return wb, ws


IMAGES = None                             # item_images.Images when pictures are on (set in main)
ITEM_COLS = (4, 5)                        # Passive, Active
RE_IDS = re.compile(r'#(\d+)')


def _name_ids():
    out = {}
    for i, c in sorted(edencore.COLL.items()):
        out.setdefault(c['name'].lower(), i)
    return out


def place_images(ws, imgs):
    """Item cells as pictures: the name moves into the cell comment ("Name #id"), the picture is anchored
    in the cell. openpyxl drops pictures when it loads a file, so all rows are redone on every save.
    Old rows with names are converted too. imgs=None turns pictures back into names."""
    from openpyxl.comments import Comment
    from openpyxl.drawing.image import Image
    from openpyxl.drawing.spreadsheet_drawing import OneCellAnchor, AnchorMarker
    from openpyxl.drawing.xdr import XDRPositiveSize2D
    from openpyxl.utils.units import pixels_to_EMU
    import io
    ws._images = []
    names = None
    px = item_images.SHOW
    for r in range(2, ws.max_row + 1):
        any_pic = False
        for col in ITEM_COLS:
            cell = ws.cell(r, col)
            if cell.comment and RE_IDS.search(cell.comment.text or ''):
                ids = [int(x) for x in RE_IDS.findall(cell.comment.text)]
            elif isinstance(cell.value, str) and cell.value.strip():
                names = names or _name_ids()
                ids = [names.get(n.strip().lower()) for n in cell.value.split(', ')]
                if None in ids:
                    continue                  # not an item name we know: leave the cell as it is
            else:
                continue
            pics = [imgs.png('collectibles', i) for i in ids] if imgs else []
            label = ', '.join('%s #%d' % (edencore.coll_name(i), i) for i in ids)
            if pics and all(pics):
                cell.value = None
                cell.comment = Comment(label, 'eden_stats', width=200, height=40)
                for k, data in enumerate(pics):
                    im = Image(io.BytesIO(data))
                    im.anchor = OneCellAnchor(
                        _from=AnchorMarker(col=col - 1, colOff=pixels_to_EMU(4 + k * (px + 4)),
                                           row=r - 1, rowOff=pixels_to_EMU(3)),
                        ext=XDRPositiveSize2D(pixels_to_EMU(px), pixels_to_EMU(px)))
                    ws.add_image(im)
                any_pic = True
            elif cell.value is None:          # pictures off / missing: back to names
                cell.value = ', '.join(edencore.coll_name(i) for i in ids)
                cell.comment = None
        cell = ws.cell(r, COL_BOSS)
        if cell.value is None and cell.comment is None:      # older rows: the ending is in the notes
            m = re.search(r'finished: (.+?) ending', str(ws.cell(r, COL_NOTES).value or ''))
            if m:
                c = m.group(1)
                cell.value = CUT_TO_BOSS.get(c)
        name = cell.comment.text if cell.comment and cell.value is None else cell.value
        if isinstance(name, str) and name.lower() in BOSS_PORTRAIT:
            data = imgs.portrait(BOSS_PORTRAIT[name.lower()], px) if imgs else None
            if data:
                cell.value, cell.comment = None, Comment(name, 'eden_stats', width=120, height=30)
                im = Image(io.BytesIO(data))
                w = im.width
                im.anchor = OneCellAnchor(
                    _from=AnchorMarker(col=COL_BOSS - 1, colOff=pixels_to_EMU(4), row=r - 1, rowOff=pixels_to_EMU(3)),
                    ext=XDRPositiveSize2D(pixels_to_EMU(w), pixels_to_EMU(px)))
                ws.add_image(im)
                any_pic = True
            elif cell.value is None:
                cell.value, cell.comment = name, None
        if any_pic:
            ws.row_dimensions[r].height = (px + 6) * 0.75
        elif ws.row_dimensions[r].height in {(s + 6) * 0.75 for s in range(16, 129)}:
            ws.row_dimensions[r].height = None


def add_row(row, path=XLSX):
    """Append the row unless its seed is already in the file. Returns 'added', 'duplicate' or raises."""
    wb, ws = _open_book(path)
    seeds = {str(ws.cell(r, 2).value).strip().upper() for r in range(2, ws.max_row + 1)}
    if row['seed_str'] in seeds:
        return 'duplicate'
    n = ws.max_row          # header is row 1 -> number of data rows + 1
    ws.append(row_values(row, n))
    for c in ('F', 'G', 'H'):
        ws['%s%d' % (c, ws.max_row)].number_format = '0.00'
    place_images(ws, IMAGES)
    wb.save(path)
    return 'added'


def add_with_retry(row, path):
    while True:
        try:
            return add_row(row, path)
        except PermissionError:
            print('  ! %s is open in another program (Excel?). Close it; retrying in 5 s...' % os.path.basename(path))
            time.sleep(5)


# --------------------------------------------------------------------------- log watcher
RE_SLOT = re.compile(r'Loading PersistentGameData from Steam Cloud: rep\+persistentgamedata(\d+)\.dat')
RE_SEED = re.compile(r'RNG Start Seed: (\S{4} \S{4}) \((\d+)\) \[(\w+), (\d+)\]')
RE_PLAYER = re.compile(r'Initialized player with Variant 0 and Subtype (\d+)')
RE_ADD = re.compile(r'Adding (collectible|trinket) (\d+) \(.*?\) to player 0 ')
RE_FRAME = re.compile(r'\[Frame:? (\d+)\]')
RE_CUTSCENE = re.compile(r'playing cutscene (\d+) \((.*?)\)')
FPS = 30                                  # game logic frames per second (the [Frame N] counter)


def fmt_time(sec):
    sec = int(sec)
    return '%d:%02d:%02d' % (sec // 3600, sec // 60 % 60, sec % 60) if sec >= 3600 else '%d:%02d' % (sec // 60, sec % 60)


def set_finish(seed_str, value, note, path=XLSX, boss=None):
    """Finish Time (and a note) for the row with this seed. Returns False if there is no such row."""
    while True:
        try:
            wb, ws = _open_book(path)
            for r in range(2, ws.max_row + 1):
                if str(ws.cell(r, 2).value).strip().upper() == seed_str:
                    ws.cell(r, COL_FINISH).value = value
                    if boss:
                        ws.cell(r, COL_BOSS).value, ws.cell(r, COL_BOSS).comment = boss, None
                    old = ws.cell(r, COL_NOTES).value or ''
                    ws.cell(r, COL_NOTES).value = (old + '; ' if old else '') + note
                    place_images(ws, IMAGES)
                    wb.save(path)
                    return True
            return False
        except PermissionError:
            print('  ! %s is open in another program (Excel?). Close it; retrying in 5 s...' % os.path.basename(path))
            time.sleep(5)


class Watcher:
    def __init__(self, xlsx):
        self.xlsx = xlsx
        self.slot = None
        self.run = None         # dict(seed, slot, kind, char, coll, trink, room)
        self.live = True        # lines arrive as the game writes them (wall clock means something)
        self.timing = None      # Eden run being played: dict(seed_str, frame, t, cut) for Finish Time
        self.homes = {}         # seed_str -> frame when it entered Home (kept over Save & Quit / Continue)

    def track(self, s):
        """Finish Time. The game logs '[Frame N]' on room and stage transitions: the game frame counter, 30/s,
        which is also the game's run timer (Game+0x264fc; it does not run during pause and transitions).
        Win: an ending cutscene, then the main menu. If the last frame line is right before the ending (the jump
        into the chest etc.), that frame is exact. The Beast is killed with no transition after Dogma's cutscene,
        and 'Game Over' has no frame either: then last frame + wall clock since it, minus cutscene videos
        (approximate; only while watching live)."""
        tm = self.timing
        now = time.monotonic()
        m = RE_FRAME.search(s)
        if m:
            tm.update(frame=int(m.group(1)), t=now, video=0.0, vstart=None, cut=None, end_t=None)
            return
        if 'Creating video from data source' in s:
            tm['vstart'] = now
            return
        if 'Destroying video clip' in s and tm.get('vstart') is not None:
            tm['video'] = tm.get('video', 0.0) + now - tm['vstart']
            tm['vstart'] = None
            return
        if 'Level::Init m_Stage 13,' in s and 'home' not in tm:
            tm['home'] = tm['frame']
            self.homes[tm['seed_str']] = tm['frame']
            return
        m = RE_CUTSCENE.search(s)
        if m and m.group(1) != '1':           # 1 = intro
            tm['cut'] = m.group(2)
            tm['boss'] = ENDINGS.get(int(m.group(1)), (None,))[0]
            tm['exact'] = tm.get('video', 0.0) == 0.0 and tm.get('end_t') is None
            tm['end_t'] = now
            return
        if 'Game Over.' in s:
            sec = self._since_frame(tm, now)
            self.timing = None
            note = 'died at ~%s' % fmt_time(sec)
            print('%s  %s: %s' % (_now(), tm['seed_str'], note))
            set_finish(tm['seed_str'], '-', note, self.xlsx)
            return
        if 'Menu Manager Init' in s:
            self.timing = None
            if not tm.get('cut'):
                return                        # Save & Quit / exit to menu: the run goes on later
            if tm['exact']:
                v, note = fmt_time(tm['frame'] / FPS), 'finished: %s ending' % tm['cut']
            else:
                v = fmt_time(self._since_frame(tm, tm['end_t']))
                note = ('finished: %s ending, time approximate (no frame in the log after %s; wall clock '
                        'minus cutscenes)' % (tm['cut'], fmt_time(tm['frame'] / FPS)))
                if not self.live:
                    v, note = '>' + fmt_time(tm['frame'] / FPS), note + ' - not watched live, lower bound only'
            if tm.get('home') is not None:
                note += '; entered Home at %s' % fmt_time(tm['home'] / FPS)
            print('%s  %s: %s -> %s' % (_now(), tm['seed_str'], note, v))
            set_finish(tm['seed_str'], v, note, self.xlsx, tm.get('boss'))

    def _since_frame(self, tm, t_end):
        sec = tm['frame'] / FPS
        if self.live:
            sec += max(0.0, t_end - tm['t'] - tm.get('video', 0.0))
        return sec

    def line(self, s):
        m = RE_SLOT.search(s)
        if m:
            self.slot = int(m.group(1))
            return
        m = RE_SEED.search(s)
        if m:
            self.finish()
            kind = m.group(3)
            self.run = None
            self.timing = None
            if kind == 'Continue':            # Save & Quit, then Continue: keep timing that run
                self.timing = dict(seed_str=m.group(1), frame=0, t=time.monotonic(), cut=None, cont=True)
                if m.group(1) in self.homes:
                    self.timing['home'] = self.homes[m.group(1)]
                return
            if kind != 'New':
                return            # Daily / Rerun / Net: not a fresh run start
            self.run = dict(seed=int(m.group(2)), slot=int(m.group(4)), log_slot=self.slot, char=None,
                            coll=[], trink=[], room=False, spawn=None, curses=0)
            return
        if self.timing is not None:
            if self.timing.get('cont') and RE_PLAYER.search(s) and int(RE_PLAYER.search(s).group(1)) not in EDEN_TYPES:
                self.timing = None
                return
            self.track(s)
        r = self.run
        if r is None:
            return
        if r['char'] is None:
            m = RE_PLAYER.search(s)
            if m:
                r['char'] = int(m.group(1))
                if r['char'] not in EDEN_TYPES:
                    print('%s  new run: character %d (not Eden), skipped' % (_now(), r['char']))
                    self.run = None
            return
        if not r['room'] and s.startswith('[INFO] - Curse of'):
            for name, bit in LOG_CURSES.items():
                if s[9:].rstrip(' !\r') == name:
                    r['curses'] |= bit
            return
        if not r['room'] and ('(Start Room)' in s or re.search(r'\] - Room \d', s)):
            r['room'] = True                  # first room of the run (Greed: "Room 1.1011(Basement (copy))")
            return
        if r['room'] and r['spawn'] is None and 'SpawnRNG seed:' in s:
            m = re.search(r'SpawnRNG seed: (\d+)', s)
            if m:
                r['spawn'] = int(m.group(1))     # start room seed (Error / Modeling Clay)
            return
        m = RE_ADD.search(s)
        if m:
            (r['coll'] if m.group(1) == 'collectible' else r['trink']).append(int(m.group(2)))
            return
        if r['room'] and ('Saving PersistentGameData' in s or 'Level::Init' in s or re.search(r'\] - Room \d', s)):
            self.finish()

    def finish(self):
        r, self.run = self.run, None
        if not r or r['char'] not in EDEN_TYPES:
            return
        slot = r['slot'] or r['log_slot']
        row = compute(r['seed'], slot, r['char'], r['spawn'], r['curses'])
        if r['log_slot'] and r['log_slot'] != r['slot']:
            row['notes'].append('slot: seed line says %d, last loaded save %d' % (r['slot'], r['log_slot']))
        ok, msg = check_against_log(row, r['coll'], r['trink'])
        if not ok:
            apply_log_items(row, r['coll'])
        row['notes'].insert(0, msg)
        print('\n%s  new %s run' % (_now(), row['character']))
        print_row(row)
        res = add_with_retry(row, self.xlsx)
        print('  -> %s' % ('added to ' + os.path.basename(self.xlsx) if res == 'added' else
                            'seed already in the file, not added'))
        if res == 'added':
            self.timing = dict(seed_str=row['seed_str'], frame=0, t=time.monotonic(), cut=None)


def _now():
    return datetime.datetime.now().strftime('%H:%M:%S')


def watch(xlsx, log=LOG, from_start=False, poll=0.25, once=False):
    w = Watcher(xlsx)
    w.live = not from_start
    pos = 0
    if not from_start and os.path.exists(log):
        # skip what is already in the log, but remember the last loaded save slot
        with open(log, 'rb') as f:
            data = f.read()
        for s in data.decode('utf-8', 'replace').splitlines():
            m = RE_SLOT.search(s)
            if m:
                w.slot = int(m.group(1))
        pos = len(data)
    print('Watching %s' % log)
    print('Rows go to %s. Start an Eden run in the game; Ctrl+C to stop.' % xlsx)
    buf = b''
    while True:
        try:
            st = os.stat(log)
            if st.st_size < pos:
                pos, buf = 0, b''          # the game rewrote log.txt (restart)
                w.run = None
                print('%s  log.txt restarted' % _now())
            if st.st_size > pos:
                with open(log, 'rb') as f:
                    f.seek(pos)
                    chunk = f.read()
                pos += len(chunk)
                buf += chunk
                *lines, buf = buf.split(b'\n')
                for ln in lines:
                    w.line(ln.decode('utf-8', 'replace'))
        except FileNotFoundError:
            pass
        if once:
            w.finish()
            return
        time.sleep(poll)


# --------------------------------------------------------------------------- CLI
def setup_images(a, ask=False):
    """--images DIR / --no-images -> global IMAGES. Prints where the pictures come from."""
    global IMAGES
    IMAGES = None
    item_images.SHOW = max(16, min(128, a.image_size))
    if a.no_images:
        print('item pictures: off (names)')
        return
    try:
        import PIL  # noqa: F401
    except ImportError:
        print('item pictures: the Pillow package is missing (python -m pip install pillow); using names')
        return
    d = item_images.find_images_dir(a.images)
    if not d:
        ex = item_images.extractor_path()
        if ex and ask and sys.stdin and sys.stdin.isatty():
            q = input('item pictures: not found. Unpack the game resources now with the game\'s own ResourceExtractor\n'
                      '  (%s, ~1 GB into the game folder, a few minutes)? [y/N] ' % ex)
            if q.strip().lower() in ('y', 'yes', 'д', 'да') and item_images.run_extractor():
                d = item_images.find_images_dir()
        if d:
            pass
        elif ex:
            print('item pictures: not found; using names.\n  To get them, unpack the game resources once with '
                  "the game's own tool:\n    python eden_stats.py extract      (runs %s)" % ex)
        else:
            print('item pictures: not found; using names.\n  Unpack the game resources with '
                  r'tools\ResourceExtractor\ResourceExtractor.exe from the game folder, '
                  'or point to them: --images <folder>')
        if not d:
            return
    IMAGES = item_images.Images(d)
    print('item pictures: %s (%d items)' % (d, len(IMAGES)))


def _img_args(ap):
    ap.add_argument('--images', metavar='DIR', help='folder with the unpacked game pictures (found automatically '
                    r'in <game>\extracted_resources)')
    ap.add_argument('--no-images', action='store_true', help='write item names instead of pictures')
    ap.add_argument('--image-size', type=int, default=item_images.SHOW, metavar='PX',
                    help='picture size in the sheet, pixels (default %(default)s)')


def main(argv):
    if not argv:
        argv = ['watch']                   # double-click on the exe / bat: start the watcher
    if argv[0] == 'extract':
        if item_images.find_images_dir():
            print('already unpacked:', item_images.find_images_dir())
            return 0
        if not item_images.extractor_path():
            print('ResourceExtractor.exe not found in the game folder (Steam libraries searched)')
            return 1
        ok = item_images.run_extractor()
        print('done: %s' % item_images.find_images_dir() if ok and item_images.find_images_dir() else 'failed')
        return 0 if item_images.find_images_dir() else 1
    if argv[0] == 'refresh':
        ap = argparse.ArgumentParser(prog='eden_stats.py refresh',
                                     description='redo item pictures (or names) in the whole xlsx')
        ap.add_argument('--xlsx', default=XLSX)
        _img_args(ap)
        a = ap.parse_args(argv[1:])
        setup_images(a)
        wb, ws = _open_book(a.xlsx)
        place_images(ws, IMAGES)
        wb.save(a.xlsx)
        print('ok:', a.xlsx)
        return 0
    if argv[0] == 'watch':
        ap = argparse.ArgumentParser(prog='eden_stats.py watch')
        _img_args(ap)
        ap.add_argument('--xlsx', default=XLSX)
        ap.add_argument('--log', default=LOG)
        ap.add_argument('--from-start', action='store_true', help='also process runs already in log.txt')
        ap.add_argument('--once', action='store_true', help='read the log once and exit (tests)')
        a = ap.parse_args(argv[1:])
        setup_images(a, ask=True)
        try:
            watch(a.xlsx, a.log, a.from_start or a.once, once=a.once)
        except KeyboardInterrupt:
            pass
        return 0
    ap = argparse.ArgumentParser(prog='eden_stats.py', description='Eden start for a seed')
    ap.add_argument('seed', nargs='+', help='seed like "XK10 E1L2" (or XK10E1L2)')
    ap.add_argument('--slot', type=int, default=1, help='save slot (only used for the unlock warning; default 1)')
    ap.add_argument('--tainted', action='store_true', help='Tainted Eden (same start as Eden)')
    ap.add_argument('--normal', action='store_true', help='normal difficulty; default is hard (only changes the floor-1 curse chance)')
    ap.add_argument('--hard', action='store_true', help=argparse.SUPPRESS)  # hard is the default; kept for old commands
    ap.add_argument('--add', action='store_true', help='also add the row to the xlsx')
    _img_args(ap)
    ap.add_argument('--xlsx', default=XLSX)
    ap.add_argument('--spawn', type=int, help='start room SpawnRNG seed from log.txt (Error / Modeling Clay); '
                    'looked up in log.txt automatically if this seed was played')
    a = ap.parse_args(argv)
    s = ' '.join(a.seed).strip()
    if len(s.replace(' ', '')) != 8:
        ap.error('seed must be 8 characters')
    try:
        edencore.str2seed(s)
    except ValueError as e:
        ap.error('bad seed: %s' % e)
    spawn = a.spawn
    if spawn is None:
        try:
            num = edencore.str2seed(s)
            spawn = next((sp for sd, sp, _ in reversed(rand_trinkets.log_runs()) if sd == num), None)
        except (OSError, ValueError):
            pass
    row = compute(s, a.slot, 30 if a.tainted else 9, spawn, difficulty=0 if a.normal else 1)
    print_row(row)
    if a.add:
        setup_images(a)
        res = add_with_retry(row, a.xlsx)
        print('-> %s' % ('added to ' + a.xlsx if res == 'added' else 'seed already in the file, not added'))
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
