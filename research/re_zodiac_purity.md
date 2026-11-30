# Zodiac (392) and Purity (407) at run start — isaac-ng.exe v1.9.7.20

Static analysis of `isaac-ng.exe` (image base 0x400000), objdump + float constants read from the file.
Code: `rand_zodiac_purity.py`. Shift numbers are indices into the 81-triplet xorshift table
(new exe: table at 0xb3fe90, 12 bytes per entry; edencore.SHIFTS matches: entry 0 (1,3,10),
5 (1,11,16), 6 (1,19,3), 12 (2,7,9), 27 (3,23,25), 35 (5,9,7)).

## Zodiac

No roll, no RNG state. **GetZodiacEffect = 0x7d0550** (`this` = player):
```
if !HasCollectible(392) return 0
stage = Game+0 ; stage = (stage==0) ? 0 : min(stage, 13)
s = Seeds[+0x18 + 4*stage]                (Seeds = Game+0x1bb84)
s = xorshift(s, triplet (2,7,9) = shift 12, loaded from 0xb3ff20)
return TABLE[s % 12]                      TABLE @0xb8ff08 =
   300 Aries, 299 Taurus, 318 Gemini, 301 Cancer, 302 Leo, 303 Virgo,
   304 Libra, 305 Scorpio, 306 Sagittarius, 307 Capricorn, 308 Aquarius, 309 Pisces
```
Seeds::set_start_seed = **0xa03cb0**: state = start; 14 x Next27 stored to Seeds+0x18.. (i-th value
= Next27^(i+1)(start)). So floor 1 uses `Next27^2(start)` (the value the vanilla log prints as
"Level::Init m_Stage 1 ... Seed N" — assumed, not checked against a log).

It is evaluated every time it is needed, so the sign is a pure function of the current stage seed:
it does not depend on when Zodiac was picked up (pickup / new level do not roll anything).
EvaluateItems uses `HasCollectible(id) || GetZodiacEffect()==id` for each sign, e.g.
Taurus speed -0.3 (0x7713c8, 0xbcf3e8), Aries +0.25 (0x771428, 0xbcf3c0), Sagittarius +0.2
(0x771460, 0xbcf384), Capricorn +0.1 speed (0x771498, 0xbcf30c) and +30 range units (0x77063f,
0xbcfac4), Capricorn / Pisces 1.0 into the flat-tears sum which is then x0.5 (0x76cd24/0x76cd50,
0x76ce85), Libra (0x7783f0, then 0x77840d). 0x76ad21 also ORs the sign's cache flags into +0x1574.
GetCollectibleNum-like 0x7791dc also counts the sign. So "add the zodiac id to the item list" in
`eden_stats.final_stats` is the right model.

Ground truth B86T Y82Z: predicted **Leo** (no stat change) — HUD equals Eden's base stats (matches;
Sagittarius would have given +0.2 speed, which the HUD does not show).

## Purity

Colour field `player+0x192c`: 0 red, 1 blue, 2 yellow, 3 orange (from EvaluateItems, below).
Effect is active only while TemporaryEffects has 407 (`0x945b90(407)` on player+0x1508).

Rolls (all `GetCollectibleRNG(407)` = 0x5b7940 -> `RNG::RandomInt(4)` = 0x7f1480 = Next(state)%4):
| where | when |
|---|---|
| 0x76ad4e in AddCollectible 0x767330 (switch on id-0xf0 at 0x76ab61) | picking up Purity: roll, AddCollectibleEffect(407) (0x945850), counter +0x2ee0 = 0 |
| 0x77e07c (damage handler) | aura active and hit: remove effect, roll (or +0x2ee0 counter up to 5 in some room state 0x42d690) |
| 0x7910e5 (player update) | countdown +0x2ee0 (-210 frames) reaches 0: roll, re-add effect |
| 0x798dce (0x798bb0, called from RemoveCollectible) | remove effect, roll |
No other code draws from the 407 RNG (only callers of 0x5b7940 with 0x197). Eden gets Purity via
AddCollectible in 0x7bc740 after Level::Init(1); no damage / remove happens before the first HUD
frame, so **start colour = first draw**.

Per-collectible RNGs, Entity_Player::Init **0x75d5e5** (same as old 0x755470):
`a = Next5(player seed)`; for i in 0..nColl-1: `RNG[i] = {state = Next6^(i+1)(a), shift 35}`
pushed into the vector at player+0x1770 (index = collectible id). player seed = Next27^15(start).
=> `colour = Next35(Next6^408(Next5(Next27^15(start)))) % 4`.

Stat amounts (EvaluateItems v1.9.7.20):
| colour | code | address | effect |
|---|---|---|---|
| red | 0 | 0x76e9a0 | damage accumulator (player+0x1474, the one that also takes flat bonuses before the final formula) += 4.0 (0xbcf94c) |
| blue | 1 | 0x76ccf9 | 2.0 (0xbcf820) into the flat tears/s sum (ebp-0x460, same sum as Capricorn/Pisces, not halved) |
| yellow | 2 | 0x771508 | speed player+0x1568 += 0.5 (0xbcf4c0) |
| orange | 3 | 0x77055c | range player+0x1484 += 120 units (0xbcfbf8) = +3.0 HUD |

Ground truth B91E ZL1V: predicted **yellow**, HUD speed 1.03 -> 1.53, rest = base (matches).

## Verified vs assumed

Verified (code read + ground truth): Zodiac formula (1 seed in game: Leo/no change), Purity colour =
first draw and yellow = +0.5 speed (1 seed in game), per-collectible RNG seeding (read in the new exe).
Random-seed check: both distributions are uniform (20k seeds).
Note: all 4 Purity test seeds predict yellow; this is a coincidence of the test set (uniform over
random seeds), so the other 3 seeds are not independent tests of the colour mapping.
Assumed / not traced to the end: red = flat damage before multipliers (follows the Eden offset path
that eden_stats already models); blue 2.0 = flat tears/s added after the fire-delay formula (traced
only into the shared flat-tears sum, which eden_stats treats as `tears_flat`); a 0.4 scale on that
sum for some player state (0x76d114 -> 0x7e3d90 returning 3/5) is assumed off for Eden.
