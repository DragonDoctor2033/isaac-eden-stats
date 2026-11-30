"""Experimental Treatment (240) and Missing No. (258) at Eden's run start (isaac-ng.exe v1.9.7.20).

Standalone: imports only edencore (same folder) and stdlib. See research/re_et_missingno.md.

Experimental Treatment, AddCollectible 0x767330 case 240 (0x76ab77), only when firstTimePickingUp:
  rng  = the player's per-collectible RNG for id 240 (player+0x1770 vector, 16 bytes per id:
         seed + shift triplet 35). Entity_Player::Init seeds it: a = N5(player seed);
         s_0 = a, s_{k+1} = N6(s_k); RNG[id].seed = s_{id+1}. Nothing draws from it before.
  arr  = [0,1,2,3,4,5,6]; for i = 6..1: j = rng.RandomInt(i+1) (0x7f1480: next N35, then % (i+1));
         swap(arr[i], arr[j])
  arr[0..3] -> +1, arr[4..5] -> -1, arr[6] -> unchanged
  0 health  : +1 -> AddMaxHearts(+2) (empty container); -1 -> AddMaxHearts(-2) only if
              max + soul + 2*bone (half hearts) > 2  (also only for player+0x2c == 0)
  1 speed   : int counter player+0x1520, EvaluateItems: speed += 0.2 * n
  2 tears   : +0x1524, flat fire rate: tears/s += 0.5 * n (after the fire-delay formula)
  3 damage  : +0x1528, flat damage += n
  4 range   : +0x152c, range units += 100 * n  (HUD += 2.5 * n)
  5 shotspd : +0x1530, shot speed += 0.2 * n
  6 luck    : +0x1534, luck += n

Missing No., AddCollectible case 258 (0x76ac5a): plays "Glitch" and calls UseActiveItem(D4) (0x5b9b40,
id 284), sets cache flags 0xffff. No stat counters are touched in v1.9.7.20 (the old 1.9.7.17 code
added RandomInt(3)-1 to each counter; that is gone). D4 rerolls passives only; at Eden's start the
only other collectible is the active (added first), so nothing changes. Floor rerolls are in the
new-level handler (0x7ae5ce, D4 again) and are not run for floor 1 (items come after Level::Init).
"""
import math
import struct

import edencore as ec

ET, MISSING_NO, D4 = 240, 258, 284
SH_ITEMVEC, SH_ITEM = 6, 35
STATS = ['health', 'speed', 'tears', 'damage', 'range', 'shotspeed', 'luck']


def _f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def item_rng_seed(start, coll_id):
    """Seed of the player's per-collectible RNG (shift 35) for coll_id, right after Entity_Player::Init."""
    s = ec.nxt(ec._n(start, 15, ec.SH_SEEDS), ec.SH_PINIT)   # a = N5(player seed)
    for _ in range(coll_id + 1):
        s = ec.nxt(s, SH_ITEMVEC)
    return s


def et_roll(start):
    """Returns {stat name: +1/-1/0} as rolled by Experimental Treatment's first pickup."""
    s = item_rng_seed(start, ET)
    arr = list(range(7))
    for i in range(6, 0, -1):
        s = ec.nxt(s, SH_ITEM)
        j = s % (i + 1)
        arr[i], arr[j] = arr[j], arr[i]
    out = {}
    for pos, stat in enumerate(arr):
        out[STATS[stat]] = 1 if pos < 4 else (-1 if pos < 6 else 0)
    return out


def experimental_treatment(start_seed, hearts=None):
    """Stat contribution of Experimental Treatment at Eden's start.
    hearts: optional dict(max=, soul=, bone=) in half hearts at the moment ET is added (Eden's
    starting hearts; the starting active is added first). Defaults to Eden's rolled hearts."""
    start = _seed(start_seed)
    r = et_roll(start)
    if hearts is None:
        es = ec.eden_stats(start)
        hearts = dict(max=es['red_hearts'], soul=es['soul_hearts'], bone=0)
    h = {}
    if r['health'] > 0:
        h['max'] = 2                       # empty container (AddMaxHearts(2), red not added)
    elif r['health'] < 0 and hearts['max'] + hearts['soul'] + 2 * hearts.get('bone', 0) > 2:
        h['max'] = -2                      # AddMaxHearts(-2); red clamps to the new max
    return dict(
        roll=r,
        speed_flat=_f32(0.2 * r['speed']),
        tears_flat=0.5 * r['tears'],
        damage_flat=float(r['damage']),
        range_flat=2.5 * r['range'],       # HUD units (internal +100 per point, 40 units = 1.0)
        shotspeed_flat=_f32(0.2 * r['shotspeed']),
        luck_flat=float(r['luck']),
        hearts=h,
        rerolled_items=[],
        where=('ints player+0x1520..0x1534 (speed,tears,dmg,range,ss,luck) read in EvaluateItems: '
               'speed += 0.2n; damage += n flat (with other flat dmg); tears/s += 0.5n flat after the '
               'fire-delay formula; range += 100n units; shot speed += 0.2n; luck += n'),
    )


def missing_no(start_seed, other_items=()):
    """Missing No. at Eden's start: no stat change. Its pickup D4 rerolls passive items only; Eden's
    other starting item is the active, so nothing is rerolled (unless other_items contains passives
    that were added BEFORE Missing No., which does not happen for Eden's normal start)."""
    return dict(
        speed_flat=0.0, tears_flat=0.0, damage_flat=0.0, range_flat=0.0, shotspeed_flat=0.0,
        luck_flat=0.0, hearts={}, rerolled_items=[],
        where=('AddCollectible case 258 only plays Glitch, uses D4 (rerolls passives; Eden has only the '
               'active then) and sets cache flags 0xffff; no stat counters. Floor rerolls start at floor 2.'),
    )


def _seed(s):
    if isinstance(s, str):
        return int(s) if s.strip().isdigit() else ec.str2seed(s)
    return s & ec.M


def hud(start_seed, contrib=None):
    """Eden's HUD values with only the stat offsets + one contribution dict (no other item effects)."""
    st = ec.eden_stats(_seed(start_seed))['stats']
    c = contrib or {}
    speed = min(max(1.0 + st['speed'] + c.get('speed_flat', 0), 0.1), 2.0)
    damage = 3.5 + st['damage'] + c.get('damage_flat', 0)
    x = st['tears'] + c.get('tears_up', 0)
    if x < 0:
        x *= 0.6866549849510193
    fd = max(16.0 - 6.0 * math.sqrt(max(x * 1.3 + 1.0, 0.0)) - 6.0 * min(x, 0.0), 5.0)
    tears = 30.0 / (fd + 1.0) + c.get('tears_flat', 0)
    rng = 6.5 + st['range'] / 40.0 + c.get('range_flat', 0)
    ss = 1.0 + st['shotspeed'] + c.get('shotspeed_flat', 0)
    luck = st['luck'] + c.get('luck_flat', 0)
    return dict(speed=speed, damage=damage, tears=tears, range=rng, shotspeed=ss, luck=luck)


def _fmt(d):
    return '  '.join('%s %.2f' % (k, d[k]) for k in ('speed', 'tears', 'damage', 'range', 'shotspeed', 'luck'))


def _hearts(red, soul):
    return '%d red containers (%d half red) + %d half soul' % (red // 2, red, soul)


if __name__ == '__main__':
    print('Experimental Treatment')
    for s in ['B971 CBZB', 'B9RS 1HPC', 'B62D FPD1', 'B4QM CYLQ']:
        st = ec.eden_start(s)
        c = experimental_treatment(s)
        up = [k for k, v in c['roll'].items() if v > 0]
        dn = [k for k, v in c['roll'].items() if v < 0]
        print('%s  %s + %s, trinket %s' % (s, st['active_name'], st['passive_name'], st['trinket']))
        print('   roll: up %s, down %s' % (', '.join(up), ', '.join(dn)))
        print('   base : %s' % _fmt(hud(s)))
        print('   HUD  : %s' % _fmt(hud(s, c)))
        mx = st['red_hearts'] + c['hearts'].get('max', 0)
        red = min(st['red_hearts'], mx)
        print('   hearts: base %s; with ET %d containers (%d full red, %s empty) + %d half soul'
              % (_hearts(st['red_hearts'], st['soul_hearts']), mx // 2, red // 2, (mx - red) // 2,
                 st['soul_hearts']))
    print('\nMissing No. (no change at start)')
    for s in ['B9Z4 ZKGK', 'B9GR XBZ4', 'B7TJ LB3Z', 'B7K1 0YAG']:
        st = ec.eden_start(s)
        c = missing_no(s, [st['active']])
        print('%s  %s + %s, trinket %s' % (s, st['active_name'], st['passive_name'], st['trinket']))
        print('   HUD  : %s' % _fmt(hud(s, c)))
        print('   hearts: %s' % _hearts(st['red_hearts'], st['soul_hearts']))
