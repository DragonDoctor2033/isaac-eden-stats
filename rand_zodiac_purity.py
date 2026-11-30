"""Zodiac (392) and Purity (407) at the start of a run, from the start seed (isaac-ng.exe v1.9.7.20).

See research/re_zodiac_purity.md for addresses and derivation.

Zodiac: no roll and no RNG state. GetZodiacEffect 0x7d0550 is evaluated on every EvaluateItems:
    stage = Game+0 (min 13), s = Seeds stage seed[stage] (Seeds+0x18+4*stage = Next27^(stage+1)(start)),
    item = TABLE[Next12(s) % 12]
so the effect is fixed per floor; on floor 1 (stage 1) it depends on Next27^2(start) only.

Purity: colour = player+0x192c, rolled by AddCollectible 0x767330 (case 407 at 0x76ad4e) as
GetCollectibleRNG(407).RandomInt(4) (= Next35(state) % 4). The per-collectible RNG vector is seeded in
Entity_Player::Init 0x75d5e5: a = Next5(player seed); RNG[i] = {Next6^(i+1)(a), shift 35}.
Rerolls happen only on damage (0x77e07c) and when the aura returns after the damage cooldown (0x7910e5),
and on removal (0x798dce); none of these run before the first HUD frame, so the start colour is the
first draw.
"""
import edencore as e

SH_STAGE, SH_ZODIAC, SH_PINIT, SH_COLL, SH_ITEM = 27, 12, 5, 6, 35
# table at 0xb8ff08 (12 dwords)
ZODIAC_TABLE = (300, 299, 318, 301, 302, 303, 304, 305, 306, 307, 308, 309)
ZODIAC_NAMES = {299: 'Taurus', 300: 'Aries', 301: 'Cancer', 302: 'Leo', 303: 'Virgo', 304: 'Libra',
                305: 'Scorpio', 306: 'Sagittarius', 307: 'Capricorn', 308: 'Aquarius', 309: 'Pisces',
                318: 'Gemini'}
PURITY = 407
# player+0x192c value -> colour and stat (EvaluateItems v1.9.7.20)
PURITY_COLORS = {
    0: ('red', {'damage_ups': 4.0}),      # 0x76e9a0: damage-up accumulator (+0x1474) += 4.0 (0xbcf94c); HUD BWMG PHSF 8.83
    1: ('blue', {'tears_flat': 2.0}),     # 0x76ccf9: flat tears/s sum += 2.0 (0xbcf820)
    2: ('yellow', {'speed_flat': 0.5}),   # 0x771508: speed (+0x1568) += 0.5 (0xbcf4c0)
    3: ('orange', {'range_flat': 3.0}),   # 0x77055c: range (+0x1484) += 120 units (0xbcfbf8) = 3.0 HUD
}
STAT_KEYS = ('speed_flat', 'damage_flat', 'damage_ups', 'tears_up', 'tears_flat', 'range_flat')


def _seed(start):
    if isinstance(start, str):
        start = int(start) if start.strip().isdigit() else e.str2seed(start)
    return start & e.M


def stage_seed(start, stage=1):
    """Seeds+0x18+4*stage (Seeds::set_start_seed 0xa03cb0: 14 x Next27 from the start seed)."""
    stage = 0 if stage <= 0 else min(stage, 13)
    return e._n(_seed(start), stage + 1, SH_STAGE)


def zodiac(start_seed, stage=1):
    s = stage_seed(start_seed, stage)
    item = ZODIAC_TABLE[e.nxt(s, SH_ZODIAC) % 12]
    return dict(item=item, name=ZODIAC_NAMES[item], stage_seed=s,
                where='GetZodiacEffect 0x7d0550: TABLE[Next12(stage seed) %% 12]; EvaluateItems treats '
                      'HasCollectible(id) || zodiac==id, so the sign acts exactly like owning that item')


def collectible_rng(start_seed, item):
    """Initial state of the player's per-collectible RNG for `item` (shift 35)."""
    a = e.nxt(e._n(_seed(start_seed), 15, SH_STAGE), SH_PINIT)   # a = Next5(player seed)
    return e._n(a, item + 1, SH_COLL)


def purity(start_seed, draws=1):
    """draws = number of RandomInt(4) calls so far (1 = right after Eden's AddCollectible)."""
    s = collectible_rng(start_seed, PURITY)
    for _ in range(draws):
        s = e.nxt(s, SH_ITEM)
    code = s % 4
    color, stat = PURITY_COLORS[code]
    out = {k: 0.0 for k in STAT_KEYS}
    out.update(stat)
    out.update(color=color, code=code,
               where='aura active (TemporaryEffects 407) -> EvaluateItems adds a flat amount by colour: '
                     'red +4 damage ups (inside the sqrt, like 4 damage-up items), blue +2.0 flat tears/s '
                     '(same sum as Capricorn/Pisces), yellow +0.5 flat speed, orange +3.0 range')
    return out


SEEDS_ZODIAC = ['B86T Y82Z', 'B7PV 0ZGE', 'B7MT 0ZXA', 'B6QQ M1A6']
SEEDS_PURITY = ['B91E ZL1V', 'B9XR JR8L', 'B686 HXC0', 'B4WW HD0M']

if __name__ == '__main__':
    import eden_stats as es

    def show(seed, extra, purity_stat=None):
        st = e.eden_stats(seed)['stats']
        it = e.eden_items(seed)
        db = es.item_stats()          # in-memory only: Purity's colour as a pseudo item (id -407)
        db.pop(-PURITY, None)
        rng_add = 0.0
        if purity_stat:
            db[-PURITY] = dict(id=-PURITY, name='Purity aura', speed_flat=purity_stat['speed_flat'],
                               damage_flat=purity_stat['damage_flat'], damage_ups=purity_stat['damage_ups'], tears_flat=purity_stat['tears_flat'])
            extra = extra + [-PURITY]
            rng_add = purity_stat['range_flat']
        sp, dm, te, notes = es.final_stats(st, [it.active, it.passive] + extra)
        rng = (260.0 + st['range']) / 40.0 + rng_add
        notes = [n.replace('?', 'Purity aura') for n in notes if 'Zodiac' not in n and 'Purity' not in n]
        return ('%s + %s  speed %.2f  damage %.2f  tears %.2f  range %.2f  %s'
                % (e.coll_name(it.active), e.coll_name(it.passive), sp, dm, te, rng, '; '.join(notes)))

    print('Zodiac (floor 1):')
    for s in SEEDS_ZODIAC:
        seed = e.str2seed(s)
        z = zodiac(seed)
        print('  %s  stage seed %d -> %s (%d)  | %s' % (s, z['stage_seed'], z['name'], z['item'],
                                                    show(seed, [z['item']])))
    print('Purity (start room):')
    for s in SEEDS_PURITY:
        seed = e.str2seed(s)
        p = purity(seed)
        line = show(seed, [], p)
        print('  %s  %-6s | %s' % (s, p['color'], line))
