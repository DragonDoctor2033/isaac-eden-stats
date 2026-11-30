"""Eden's random trinkets at run start: Broken Syringe (132), Modeling Clay (166), Error (75).

isaac-ng.exe v1.9.7.20, static analysis (research/re_random_trinkets.md).

Run start order (Game "New" run 0x6fbf0d..0x6fc121): Level::Init + start room (log "Room 1.2(Start Room)",
"SpawnRNG seed: N") -> per player 0x7c52c0 (Eden: AddTrinket at 0x7c6886, then items) -> 0x9d3c30 = the
new-room handler 0x7b1360 for every player. So the per-room trinket effects DO run once for the start room,
after Eden holds the trinket. The on-pickup cases (0x7b6345, 0x7b636f) only run when Game+0x26628 >= 2
(0 in a normal offline run; starting trinkets are also skipped when it is >= 2, 0x7c65fb), so they do not.

    python -I rand_trinkets.py "SEED STR" [--spawn N]     # N = start room "SpawnRNG seed" from log.txt
    python -I rand_trinkets.py --log                      # all runs in log.txt
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import edencore as e  # noqa: E402

SH_SEEDS, SH_PINIT, SH_TRVEC, SH_ITEM = 27, 5, 7, 35
SH_ROOM = 12            # RoomDescriptor::InitSeeds 0x42cab0, RNG(seed arg, 0xb3ff20)
SH_ERROR = 13           # Error: RNG(spawn seed, 0xb3ff2c = (2,7,25))
SH_CLAY = 55            # Modeling Clay: RNG(spawn seed, 0xb40124 = (7,17,21))

# Broken Syringe table (0xbd09a0, 0xbd0b40), index = Next & 7
SYRINGE = [13, 14, 240, 70, 143, 345, 493, 496]
SYRINGE_NAMES = {13: 'The Virus', 14: 'Roid Rage', 240: 'Experimental Treatment', 70: 'Growth Hormones',
                 143: 'Speed Ball', 345: 'Synthoil', 493: 'Adrenaline', 496: 'Euthanasia'}
LOG = os.path.join(os.path.expanduser('~'), 'Documents', 'My Games', 'Binding of Isaac Repentance+', 'log.txt')


def _seed(s):
    if isinstance(s, str):
        return int(s) if s.strip().isdigit() else e.str2seed(s)
    return s & e.M


def trinket_rng_seed(start, trinket_id):
    """Entity_Player::Init 0x75d756: t0 = N5(a), a = N5(player seed); RNG[j] = N7^(j+1)(t0), shift 35."""
    a = e.nxt(e._n(_seed(start), 15, SH_SEEDS), SH_PINIT)
    return e._n(e.nxt(a, SH_PINIT), trinket_id + 1, SH_TRVEC)


def mult(trinket):
    """GetTrinketMultiplier for Eden's only trinket (Mom's Box as passive adds 1, pass it yourself)."""
    return 2 if trinket & 0x8000 else 1


def broken_syringe(seed, m=1):
    """New-room handler 0x7b145e: if Random() % (4 // m) == 0 (global MT, time seeded -> NOT predictable;
    always when 4 // m == 0) -> 0x7e4060: id = SYRINGE[Next35(RNG132) & 7], AddCollectibleEffect(id)
    (temporary for the room; counts as holding the item for stats, but Experimental Treatment's rolls only run
    in AddCollectible, so as an effect it gives nothing). Returns the chosen collectible and the chance."""
    s = e.nxt(trinket_rng_seed(seed, 132), SH_ITEM)
    cid = SYRINGE[s & 7]
    n = 4 // m
    return dict(collectible=cid, name=SYRINGE_NAMES[cid], chance=1.0 if n == 0 else 1.0 / n)


def modeling_clay(spawn_seed, m=1):
    """New-room handler 0x7b1588: RNG(spawn seed, 55); RandomInt(2 // m) == 0 -> 0x7e4250: next draw is the
    seed for ItemPool::GetCollectible(pool for the room -> treasure pool 0 for the start room, filter 0x7e4350)
    and the item is held as player+0x1fb8 until the next room. The item itself needs an ItemPool port (pool
    state after Eden's 2 items, unlocks) -> not computed here; returns whether it triggers and the pool seed."""
    s1 = e.nxt(spawn_seed, SH_CLAY)
    n = 2 // m
    trig = n <= 1 or s1 % n == 0
    return dict(triggers=trig, pool_seed=e.nxt(s1, SH_CLAY) if trig else None)


def error_trinket(spawn_seed):
    """GetTrinketMultiplier 0x7d4445: Error acts as trinket RandomInt(189)+1 of RNG(current room spawn seed,
    (2,7,25)); fresh RNG each call -> fixed per room. Goes through the normal trinket code (also HasTrinket,
    which is mult > 0), with Error's multiplier."""
    return e.nxt(spawn_seed, SH_ERROR) % 189 + 1


def start_spawn_candidates(seed, draws=(36, 37, 44, 45, 52, 53)):
    """Start room SpawnSeed = N12^2(Level RNG draw #j), Level RNG = shift 35 seeded with the stage seed
    N27^2(start). j depends on map generation (11/11 logged runs: j in {36,37,44,45}); exact j needs level
    generation. Returns {j: spawn seed}."""
    lv = e._n(_seed(seed), 2, SH_SEEDS)
    out, s = {}, lv
    for j in range(1, max(draws) + 1):
        s = e.nxt(s, SH_ITEM)
        if j in draws:
            out[j] = e.nxt(e.nxt(s, SH_ROOM), SH_ROOM)
    return out


def log_runs(path=LOG):
    """[(start seed, start room spawn seed, trinket or None)] from the vanilla log."""
    runs, cur = [], None
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            m = re.search(r'RNG Start Seed: \S+ \S+ \((\d+)\)', line)
            if m:
                cur = dict(seed=int(m.group(1)), spawn=None, trinket=None, start_room=False)
                runs.append(cur)
                continue
            if cur is None:
                continue
            if 'Start Room' in line:
                cur['start_room'] = True
            m = re.search(r'SpawnRNG seed: (\d+)', line)
            if m and cur['start_room'] and cur['spawn'] is None:
                cur['spawn'] = int(m.group(1))
            m = re.search(r'Adding trinket (\d+)', line)
            if m and cur['trinket'] is None:
                cur['trinket'] = int(m.group(1))
    return [(r['seed'], r['spawn'], r['trinket']) for r in runs if r['spawn'] is not None]


def report(seed, spawn=None):
    seed = _seed(seed)
    it = e.eden_items(seed)
    t, m = it.trinket & 0x7fff, mult(it.trinket)
    print('%s  trinket %d%s' % (e.seed2str(seed), t, ' (golden)' if it.trinket & 0x8000 else ''))
    bs = broken_syringe(seed, m)
    print('  Broken Syringe (if held): %s %d, chance %.0f%% (global MT, not seed-determined)'
          % (bs['name'], bs['collectible'], 100 * bs['chance']))
    cands = start_spawn_candidates(seed)
    if spawn is not None:
        print('  start room spawn seed %d: Error -> trinket %d; Modeling Clay -> %s'
              % (spawn, error_trinket(spawn), modeling_clay(spawn, m)))
    for j, sp in cands.items():
        print('  candidate j=%d spawn %d: Error -> %d, Clay triggers %s'
              % (j, sp, error_trinket(sp), modeling_clay(sp, m)['triggers']))


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == '--log':
        for s, sp, t in log_runs():
            j = [k for k, v in start_spawn_candidates(s).items() if v == sp]
            print(e.seed2str(s), 'spawn', sp, 'j', j, 'trinket', t, 'Error would be', error_trinket(sp))
    elif a:
        sp = int(a[a.index('--spawn') + 1]) if '--spawn' in a else None
        report(a[0], sp)
    else:
        print(__doc__)
