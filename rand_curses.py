"""Floor-1 curses of a new run from the run seed (The Binding of Isaac: Repentance+ v1.9.7.20).

Port of the curse roll in Level::Init (0x74c3f0 area, roll at 0x74c86e..0x74cbb7 in v1.9.7.20); see
research/re_curses.md. Pure Python, no game process, read-only on the save file.

    stage_seed(run_seed, stage=1)            -> u32 stage seed (Seeds+0x18+4*stage)
    floor1_curses(run_seed, difficulty=0, isaac_killed=True, black_candle=False, greed=False,
                  achievements=None, daily_modifier=0) -> curse bitmask
    read_save(slot_or_path)                  -> dict(achievements=set, isaac_kills=int) or None

Curse bits: 1 Darkness, 2 Labyrinth, 4 Lost, 8 Unknown, 0x10 Cursed, 0x20 Maze, 0x40 Blind, 0x80 Giant.

Inputs that matter on floor 1:
  * run seed (log.txt "RNG Start Seed: XXXX XXXX (N) [New, slot]");
  * difficulty: normal 1/10 or 1/5, hard 1/6 or 1/3 (greed/greedier use the normal chance, and Lost, Maze and
    Labyrinth cannot be picked there). log.txt does not print the difficulty;
  * achievement 33 (save chunk 1): without it floor 1 never rolls a curse;
  * PGD counter 11 (ISAAC_KILLS, save chunk 2) != 0 -> chance 1/5 normal, 1/3 hard (else 1/10, 1/6);
  * Black Candle (260) held by a player at Level::Init(1): no roll. A new run gives the starting items after
    Level::Init(1) (Eden included), so this is False for every fresh run.
The game prints the rolled curse itself: "Curse of the Unknown" etc. right after "Level::Init m_Stage 1, ...".
"""
import glob
import os
import re
import struct
import sys

M = 0xffffffff
DARKNESS, LABYRINTH, LOST, UNKNOWN, CURSED, MAZE, BLIND, GIANT = 1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80
CURSE_NAMES = {DARKNESS: 'Darkness', LABYRINTH: 'Labyrinth', LOST: 'Lost', UNKNOWN: 'Unknown', CURSED: 'Cursed',
               MAZE: 'Maze', BLIND: 'Blind', GIANT: 'Giant'}
# log.txt lines printed by the roll (0x74ca4a..0x74cab8)
LOG_LINES = {'Curse of the Labyrinth!': LABYRINTH, 'Curse of the Lost!': LOST, 'Curse of Darkness!': DARKNESS,
             'Curse of the Unknown': UNKNOWN, 'Curse of Maze': MAZE, 'Curse of Blind': BLIND}
ACH_CURSES = 33          # PGD achievement checked at Manager+0x6d: needed for any floor-1 curse
ACH_CURSES_EARLY = 4     # Manager+0x50: 1/30 (hard 1/20) on other floors; no effect on floor 1
BLACK_CANDLE = 260
DIFF_NORMAL, DIFF_HARD, DIFF_GREED, DIFF_GREEDIER = 0, 1, 2, 3


def _rng(s, a, b, c):
    s ^= s >> a
    s ^= (s << b) & M
    s ^= s >> c
    return s & M


def _seeds_next(s):          # Seeds chain, shift index 27 = (3, 23, 25) (edencore SH_SEEDS)
    return _rng(s, 3, 23, 25)


def _level_next(s):          # Level RNG / curse RNG, shift index 35 = (5, 9, 7) (table 0xb40034)
    return _rng(s, 5, 9, 7)


def stage_seed(run_seed, stage=1):
    """Stage seed as Level::Init logs it ("Seed N"): run seed advanced stage+1 times with shift 27.
    Valid for stages 1..13 (Seeds keeps 14 slots; Level::Init clamps the index to 13)."""
    s = run_seed & M
    for _ in range(min(max(stage, 0), 13) + 1):
        s = _seeds_next(s)
    return s


def curse_chance(stage, difficulty=0, isaac_killed=True, achievements=None, daily=False):
    """N of the 1-in-N roll (0 = no roll) as computed at 0x74c86e..0x74c93b."""
    has = (lambda i: True) if achievements is None else (lambda i: i in achievements)
    hard = difficulty == DIFF_HARD
    n = 40 if hard else 80
    if has(ACH_CURSES_EARLY) or daily:
        n = 20 if hard else 30
    if has(ACH_CURSES) or daily:
        n = 6 if hard else 10
    if isaac_killed or daily:
        n = 3 if hard else 5
    if stage == 1 and not (has(ACH_CURSES) or daily):
        n = 0
    return n


def roll_curse(seed_for_roll, chance, greed=False, daily=False):
    """The roll on a copy of the level RNG (0x74c96a..0x74cab4). Returns one curse bit or 0."""
    if chance <= 0:
        return 0
    s = _level_next(seed_for_roll)
    if s % chance:                                   # RandomInt(chance) 0x7f1480 != 0 -> no curse
        return 0
    s = _level_next(s)
    pick = s % 6                                     # jump table 0x74d96c
    if pick == 0:
        return 0 if greed else LABYRINTH             # 0x73ff40: odd stage < 8, not greed, challenge != 44
    if pick == 1:
        return 0 if greed else LOST
    if pick == 2:
        return DARKNESS
    if pick == 3:
        return UNKNOWN
    if pick == 4:
        return 0 if greed else MAZE
    return 0 if daily else BLIND


def floor1_curses(run_seed, difficulty=0, isaac_killed=True, black_candle=False, greed=False,
                  achievements=None, daily_modifier=0):
    """Curse bitmask of floor 1 of a new (non-challenge) run, before MC_POST_CURSE_EVAL mods.

    difficulty: 0 normal, 1 hard, 2 greed, 3 greedier (greed=True forces greed rules).
    isaac_killed: PGD counter 11 != 0. achievements: None = all unlocked, else a set of unlocked ids.
    black_candle: a player holds Black Candle at Level::Init(1) (never true for a fresh run).
    daily_modifier: daily-run modifier id (0x12 no curses, 0x25 adds Lost|Unknown|Blind); 0 for normal runs.
    """
    greed = greed or difficulty in (DIFF_GREED, DIFF_GREEDIER)
    s = stage_seed(run_seed, 1)
    s = _level_next(_level_next(s))                  # Level RNG: seeded, Next at 0x74c6cb and 0x74c757
    daily = daily_modifier != 0
    chance = curse_chance(1, difficulty, isaac_killed, achievements, daily)
    curses = 0
    if not black_candle and daily_modifier != 0x12:
        curses = roll_curse(s, chance, greed, daily)
    if daily_modifier == 0x25:
        curses |= LOST | UNKNOWN | BLIND
    return curses


def curse_names(mask):
    return [n for b, n in sorted(CURSE_NAMES.items()) if mask & b]


# --------------------------------------------------------------------------- save (read-only)
def find_save(slot):
    roots = [os.path.expandvars(r'%ProgramFiles(x86)%\Steam\userdata'), r'C:\Program Files (x86)\Steam\userdata']
    found = []
    for r in roots:
        found += glob.glob(os.path.join(r, '*', '250900', 'remote', 'rep+persistentgamedata%d.dat' % slot))
    return max(found, key=os.path.getmtime) if found else None


def read_save(slot_or_path):
    """Achievements (chunk 1, byte per id) and ISAAC_KILLS (chunk 2 = u32 counters, index 11) of a save slot."""
    p = find_save(slot_or_path) if isinstance(slot_or_path, int) else slot_or_path
    if not p:
        return None
    try:
        d = open(p, 'rb').read()
    except OSError:
        return None
    if not d.startswith(b'ISAACNGSAVE'):
        return None
    sizes = {1: 1, 2: 4, 3: 4, 4: 1, 5: 1, 6: 1, 7: 1, 8: 4, 9: 4, 10: 1}
    o, ach, kills = 20, set(), 0
    while o + 12 <= len(d):
        typ, _size, cnt = struct.unpack_from('<3I', d, o)
        if typ not in sizes:
            break
        if typ == 1:
            ach = {i for i in range(1, cnt) if d[o + 12 + i]}
        elif typ == 2 and cnt > 11:
            kills = struct.unpack_from('<I', d, o + 12 + 4 * 11)[0]
        o += 12 + cnt * sizes[typ]
    return dict(path=p, achievements=ach, isaac_kills=kills)


def from_save(run_seed, slot=1, difficulty=0):
    sv = read_save(slot)
    if sv is None:
        return floor1_curses(run_seed, difficulty)
    return floor1_curses(run_seed, difficulty, isaac_killed=sv['isaac_kills'] != 0, achievements=sv['achievements'])


# --------------------------------------------------------------------------- self-test
def _parse_log(path):
    """[(run_seed, slot, difficulty or None, logged stage-1 seed, logged curse mask)] for every new run."""
    lines = open(path, encoding='utf-8', errors='replace').read().splitlines()
    diffs = {}
    for l in lines:
        m = re.search(r'\[GT\] RUN \S+ \S+ (\d+) difficulty=(\d+)', l)
        if m:
            diffs.setdefault(int(m[1]), int(m[2]))
    out, cur = [], None
    for i, l in enumerate(lines):
        m = re.search(r'RNG Start Seed: \S+ \S+ \((\d+)\) \[(\w+), (\d+)\]', l)
        if m:
            cur = (int(m[1]), m[2], int(m[3]))
            continue
        m = re.search(r'Level::Init m_Stage 1, m_StageType \d+ Seed (\d+)', l)
        if m and cur and cur[1] == 'New':
            c = 0
            for l2 in lines[i + 1:i + 4]:
                c |= LOG_LINES.get(l2.replace('[INFO] - ', '').strip(), 0)
            out.append((cur[0], cur[2], diffs.get(cur[0]), int(m[1]), c))
            cur = None
    return out


def _selftest():
    ok = 0
    pairs = [(3614706508, 1165613857), (2724570176, 2464953084), (68681767, 28860460), (1433357980, 231404499),
             (3407230967, 3744100201)]
    ok = sum(stage_seed(r) == s for r, s in pairs)
    print('stage_seed: %d/%d' % (ok, len(pairs)))

    gt = r'D:\Tools\isaac-seed-inspector\groundtruth'
    runs = []
    for p in sorted(glob.glob(os.path.join(gt, '*.txt'))):
        runs += [(os.path.basename(p),) + r for r in _parse_log(p)]
    n = good = seedok = 0
    hist = {}
    other = []
    for fn, rs, slot, diff, logged_seed, logged in runs:
        seedok += stage_seed(rs) == logged_seed
        if slot != 1 or diff is None:                # slot 1 = full save (all achievements, Isaac killed)
            other.append((fn, rs, slot, diff, logged))
            continue
        p = floor1_curses(rs, diff)
        n += 1
        good += p == logged
        hist[logged] = hist.get(logged, 0) + 1
        if p != logged:
            print('  MISMATCH', fn, rs, 'diff', diff, 'logged', hex(logged), 'pred', hex(p))
    print('ground truth v1.9.7.17 (slot 1, difficulty from [GT] RUN): curses %d/%d, stage seeds %d/%d'
          % (good, n, seedok, len(runs)))
    print('  logged masks:', ', '.join('%s x%d' % ('+'.join(curse_names(k)) or 'none', v) for k, v in sorted(hist.items())))
    for fn, rs, slot, diff, logged in other:
        print('  other run %s %d slot %d diff %s: logged %s; pred no ach33 %s, ach33+kills %s, ach33 no kills %s'
              % (fn, rs, slot, diff, hex(logged), hex(floor1_curses(rs, diff or 0, achievements=set())),
                 hex(floor1_curses(rs, diff or 0)), hex(floor1_curses(rs, diff or 0, isaac_killed=False))))

    # the user's sheet (v1.9.7.20, slot 1): Health "?" <=> Curse of the Unknown on floor 1
    sheet = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tests', 'sheet_2026-11-30.csv')
    if os.path.exists(sheet):
        import csv
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from edencore import str2seed
        rows = []
        for row in csv.reader(open(sheet, encoding='utf-8-sig')):
            try:
                rows.append((str2seed(row[1]), '?' in row[2]))
            except (ValueError, IndexError, KeyError):
                pass
        for d, name in ((0, 'normal'), (1, 'hard')):
            g = sum(bool(floor1_curses(s, d) & UNKNOWN) == q for s, q in rows)
            print('sheet v1.9.7.20 as %s: Unknown yes/no %d/%d (sheet has %d "?")'
                  % (name, g, len(rows), sum(q for _, q in rows)))

    log = os.path.expandvars(r'%USERPROFILE%\Documents\My Games\Binding of Isaac Repentance+\log.txt')
    if os.path.exists(log):
        for rs, slot, diff, s1, logged in _parse_log(log):
            print('current log.txt run %d slot %d: logged %s, pred normal %s hard %s'
                  % (rs, slot, hex(logged), hex(floor1_curses(rs, 0)), hex(floor1_curses(rs, 1))))


if __name__ == '__main__':
    if len(sys.argv) > 1:
        from edencore import str2seed
        diff = DIFF_HARD if '--hard' in sys.argv else DIFF_NORMAL      # usage: rand_curses.py "XXXX XXXX" [--hard]
        a = ' '.join(x for x in sys.argv[1:] if not x.startswith('--'))
        seed = int(a) if a.isdigit() else str2seed(a)
        c = floor1_curses(seed, diff)
        print('%s stage1 seed %d difficulty %d: curses 0x%x %s' % (a, stage_seed(seed), diff, c, curse_names(c)))
    else:
        _selftest()
