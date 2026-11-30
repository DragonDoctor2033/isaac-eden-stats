"""Eden's start from a seed, self-contained (no game files, no isaac-seed-inspector needed).

Port of isaac-seed-inspector/tools/eden.py (items, hearts, stat offsets) with its tables frozen into
data/eden_data.json by tools/make_data.py. Same results as eden.py (tests/verify.py --portable)."""
import json
import os
import struct
import sys
from collections import namedtuple

M = 0xffffffff
SH_SEEDS, SH_PINIT, SH_EDEN, SH_POOL, SH_TRINKET, SH_RETRY, SH_GOLD = 27, 5, 2, 3, 2, 35, 19
NO_TRINKET = 88


def _base():
    return getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))


with open(os.path.join(_base(), 'data', 'eden_data.json'), encoding='utf-8') as _f:
    DATA = json.load(_f)
SHIFTS = [tuple(t) for t in DATA['shifts']]
COLL = {int(k): v for k, v in DATA['coll'].items()}
N_COLL = DATA['n_coll']
N_TRINK = DATA['n_trink']
TRINK_OK = DATA['trink_ok']
ELIG = [0] * N_COLL
Q0 = [0] * N_COLL
for _i, _c in COLL.items():
    ELIG[_i] = _c['elig']
    Q0[_i] = _c['q0']


def nxt(s, idx):
    a, b, c = SHIFTS[idx]
    s ^= (s >> a); s ^= (s << b) & M; s ^= (s >> c)
    return s & M


def _n(s, k, idx):
    for _ in range(k):
        s = nxt(s, idx)
    return s


# --------------------------------------------------------------------------- seed strings
ALPHA = 'ABCDEFGHJKLMNPQRSTWXYZ01234V6789'


def _checksum(num):
    c = 0
    while num:
        c = (c + (num & 0xff)) & 0xff
        num >>= 5
        c = ((c << 1) + (c >> 7)) & 0xff
    return c


def str2seed(s):
    s = s.strip().upper().replace(' ', '')
    if len(s) != 8:
        raise ValueError('seed must be 8 chars')
    v = [ALPHA.index(ch) for ch in s]
    num = 0
    for x in v[:6]:
        num = (num << 5) | x
    num = ((num << 2) | (v[6] >> 3)) & M
    num ^= 0xfef7ffd
    if _checksum(num) != (((v[6] & 7) << 5) | v[7]):
        raise ValueError('bad checksum')
    return num


def seed2str(num):
    c = _checksum(num)
    bits = ((num ^ 0xfef7ffd) << 8) | c
    chars = [ALPHA[(bits >> (35 - 5 * i)) & 31] for i in range(8)]
    return ''.join(chars[:4]) + ' ' + ''.join(chars[4:])


# --------------------------------------------------------------------------- seed chain
def init_seed(start):
    return _n(_n(start, 15, SH_SEEDS), 5, SH_PINIT)


def pool_seed(start):
    return _n(start, 17, SH_SEEDS)


def get_trinket(start):
    """ItemPool::GetTrinket(false), first draw of a fresh pool (only needed for golden NO!)."""
    n = N_TRINK
    r = nxt(nxt(pool_seed(start), SH_POOL), SH_TRINKET)
    idx = r % n
    loc = r
    tries = n >> 1
    while not TRINK_OK[idx]:
        loc = nxt(loc, SH_RETRY)
        idx = loc % n
        tries -= 1
        if tries <= 0:
            loc = nxt(loc, SH_RETRY)
            idx = loc % n
            for _ in range(n):
                idx = (idx + 1) % n
                if TRINK_OK[idx]:
                    break
            else:
                return 0
            break
    if nxt(r, SH_GOLD) % 50 == 0:
        idx |= 0x8000
    return idx


EdenItems = namedtuple('EdenItems', 'active passive trinket')


def eden_items(seed):
    """Entity_Player 0x7bc740 Eden block: pocket roll, then 100 tries for an active and a passive."""
    s = nxt(init_seed(seed), SH_EDEN)
    trinket = 0
    if s % 3 == 0:
        trinket = get_trinket(seed)
    else:
        s = nxt(s, SH_EDEN)
        if not s & 1:
            s = nxt(nxt(s, SH_EDEN), SH_EDEN)       # card / pill roll (own RNG copy, not needed here)
    nq = trinket == (NO_TRINKET | 0x8000)
    n = N_COLL - 1
    act = pas = 0
    for _ in range(100):
        s = nxt(s, SH_EDEN)
        i = s % n + 1
        e = ELIG[i]
        if not e or (nq and Q0[i]):
            continue
        if e == 3:
            act = act or i
        else:
            pas = pas or i
        if act and pas:
            break
    return EdenItems(act, pas, trinket)


def _f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


_K = struct.unpack('<f', bytes.fromhex('feff7f2f'))[0]


def _unit(t):
    return _f32(_f32(float(t)) * _K)


def eden_stats(seed):
    """Entity_Player 0x7bbbd0 Eden block: hearts (half hearts), pickups, stat offsets."""
    s1 = nxt(init_seed(seed), SH_EDEN)
    red = (s1 & 3) * 2
    s2 = nxt(s1, SH_EDEN)
    soul = (s2 % (4 - (s1 & 3))) * 2
    if red == 0 and soul <= 2:
        soul = 4
    coins = bombs = keys = 0
    st = s3 = nxt(s2, SH_EDEN)
    if s3 % 3:
        st = s4 = nxt(s3, SH_EDEN)
        if s4 & 1:
            st = s5 = nxt(s4, SH_EDEN)
            r = s5 % 3
            if r == 0:
                st = nxt(s5, SH_EDEN)
                coins = st % 5 + 1
            elif r == 1:
                keys = 1
            else:
                st = nxt(s5, SH_EDEN)
                bombs = st % 2 + 1
    t = []
    for _ in range(6):
        st = nxt(st, SH_EDEN)
        t.append(_unit(st))
    stats = dict(
        damage=_f32(_f32(t[0] + t[0]) - 1.0),
        speed=_f32(_f32(t[1] * _f32(0.3)) - _f32(0.15)),
        tears=_f32(_f32(t[2] * 1.5) - 0.75),
        range=_f32(_f32(t[3] * 120.0) - 60.0),
        shotspeed=_f32(_f32(t[4] * 0.5) - 0.25),
        luck=_f32(_f32(t[5] + t[5]) - 1.0),
    )
    return dict(red_hearts=red, soul_hearts=soul, coins=coins, bombs=bombs, keys=keys, stats=stats)


def coll_name(i):
    c = COLL.get(i)
    return c['name'] if c else '?'


def eden_start(seed):
    if isinstance(seed, str):
        seed = int(seed) if seed.strip().isdigit() else str2seed(seed)
    seed &= M
    it = eden_items(seed)
    out = dict(seed=seed, seed_str=seed2str(seed), active=it.active, passive=it.passive,
               active_name=coll_name(it.active) if it.active else None,
               passive_name=coll_name(it.passive) if it.passive else None,
               trinket=it.trinket)
    out.update(eden_stats(seed))
    return out
