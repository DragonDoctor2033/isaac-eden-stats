# Experimental Treatment (240) and Missing No. (258) at Eden's run start, isaac-ng.exe v1.9.7.20

Static analysis of the new exe (objdump of isaac-ng.exe, image base 0x400000) + in-game ground truth
from the coordinator (HUD at run start). Implementation: `rand_et_missingno.py`.

## Addresses (v1.9.7.20)

| what | VA |
|---|---|
| Entity_Player::AddCollectible (id, charge, firstTime, slot, varData, pool) | 0x767330 |
| per-item RNG pointer: `[ebp-0x1d0] = player+0x1770 + 16*id` | 0x767df6..0x767e05 |
| firstTime flag `[ebp-0x1bc] = arg3` | 0x7675ae |
| post-switch on id (jump table 0x76b404/0x76b428, id-0xf0) | 0x76ab4b |
| Experimental Treatment case | 0x76ab77..0x76ac55 (stat jump table 0x76b4f4) |
| Missing No. case | 0x76ac5a..0x76acb4 |
| RNG::RandomInt(n) (thiscall; struct {seed, s1, s2, s3}; next then `% n`) | 0x7f1480 |
| AddMaxHearts(n, ...) (ET health) | 0x760a80 |
| UseActiveItem (Missing No. -> D4, id 0x11c) | 0x5b9b40 |
| Missing No. new-level handler (HasCollectible(258) -> D4 + Glitch) | 0x7ae5ce |
| EvaluateItems readers of the counters | speed 0x770fa1, tears 0x76cd8e, damage 0x76eccb, range 0x76fe9d, shot speed 0x76f9a5, luck 0x77775a |
| constants | 0.2 @0xbcf384, 0.5 @0xbcf4c0, 100.0 @0xbcfbc8, ET index table {0,1,2,3} @0xb90e70 (+4,5,6 immediates) |
| "Glitch" string | 0xb8f224 |

## Experimental Treatment

Runs inside AddCollectible only when firstTime != 0 (Eden's start: AddCollectible(id,-1,1,0,0,0)).

RNG: the player's per-collectible RNG of id 240 (vector player+0x1770, 16 bytes per id, shift triplet
35). Seeding (Entity_Player::Init, old 0x755470 decompile; confirmed by the ground-truth match):
`a = N5(player seed)` where player seed = `N27^15(start)`; `s_0 = a; s_{k+1} = N6(s_k)`; entry k gets
seed `s_{k+1}`. So RNG(240).seed = N6^241(a). Nothing draws from it before ET's own case (verified by
the ground-truth seed: the roll with 0 pre-draws matches; 1 or 2 pre-draws would not).

```
arr = [0,1,2,3,4,5,6]
for i = 6 downto 1: j = RandomInt(i+1) (s = N35(s); j = s % (i+1)); swap(arr[i], arr[j])
for pos 0..5: sign = +1 if pos < 4 else -1          (arr[6] is untouched)
  0 health : if player+0x2c == 0 and (max + soul + 2*[+0x1d88] > 2 or sign > 0): AddMaxHearts(2*sign, 0)
  1 speed  : [+0x1520] += sign      2 tears : [+0x1524] += sign     3 damage : [+0x1528] += sign
  4 range  : [+0x152c] += sign      5 shot speed : [+0x1530] += sign 6 luck : [+0x1534] += sign
```
(+0x1d88 is assumed to be bone hearts; Eden has none at start.) +health gives an EMPTY container
(ground truth). -health removes a container (red clamps) when the condition holds; with Eden's
hearts at start the condition always holds unless he has <= 1 heart in total.

How the int counters n enter EvaluateItems (cache-flag sections):
* speed: `(n + other) * 0.2 + ...` -> +0.2 n speed (flat)
* tears: `(... + n) * 0.5` into the flat fire-rate accumulator -> +0.5 n tears/s added AFTER the
  fire-delay formula (ground truth: 1.95 -> 2.45). Use `tears_flat`, NOT `tears_up`.
* damage: n added (as float) to the flat damage sum -> +n damage flat (3.81 -> 2.81)
* range: n is added to the range-up count, the sum is multiplied by 100.0 units -> +2.5 n HUD range
* shot speed: `(n + other) * 0.2` -> +0.2 n
* luck: +n

## Missing No.

v1.9.7.20 AddCollectible case 258 (firstTime only): if main player, UseActiveItem(D4 = 284) and play
"Glitch"; then cache flags = 0xffff. **No stat counters are changed** (v1.9.7.17 added
`RandomInt(3)-1` to each of the six counters here; that code is gone). D4 rerolls passive
collectibles only; Eden's active is added before the passive, so the only other item at that moment
is the active and nothing changes. The floor reroll (D4) is in the new-level handler 0x7ae5ce,
which is not run for floor 1 (Eden's items are added after Level::Init(1)). Hearts unchanged.

Ground truth B9Z4 ZKGK (The Nail + Missing No.): HUD = Eden's base exactly, log shows The Nail and
Missing No. kept. -> matches.

## Verification / status

* Verified in game (coordinator HUD, 1 seed each):
  * B971 CBZB ET: predicted up shot speed, health, tears, luck / down speed, damage ->
    speed 0.80, tears 2.45, damage 2.81, range 6.55, shot speed 0.96, luck 1.55, +1 empty container:
    exact match (chance of a random match ~1/105).
  * B9Z4 ZKGK Missing No.: no change, exact match.
* Read from code, not run: the stat index -> counter mapping (code), the scales 0.2/0.5/100 (constants),
  the -health condition, range clamping by other items, Missing No.'s D4 not touching Missing No.
  itself (ground truth says it stays).
* Assumed: AddMaxHearts(-2) on 3 containers -> 2 containers with red clamped (B4QM CYLQ case).
* Not modelled in the HUD printout: other items' / trinkets' own stat effects (e.g. trinkets 165, 128,
  127 in the test seeds, Mom's Box) -- the printout is Eden offsets + this item only.

## Predicted HUD (python rand_et_missingno.py)

| seed | items | speed | tears | damage | range | shot sp. | luck | hearts |
|---|---|---|---|---|---|---|---|---|
| B971 CBZB | Mega Blast + ET | 0.80 | 2.45 | 2.81 | 6.55 | 0.96 | 1.55 | 1 empty container + 2 soul (verified) |
| B9RS 1HPC | Magic Skin + ET | 0.78 | 1.60 | 4.67 | 7.86 | 0.75 | 0.48 | 1 empty container + 3 soul |
| B62D FPD1 | Mr. Boom + ET | 1.31 | 2.72 | 1.96 | 10.50 | 1.20 | 0.78 | 1 red + 1 empty container + 1 soul |
| B4QM CYLQ | Box of Spiders + ET | 1.12 | 2.35 | 3.96 | 8.24 | 1.07 | 0.05 | 2 red containers (was 3) |
| B9Z4 ZKGK | The Nail + Missing No. | 0.87 | 1.83 | 2.87 | 7.27 | 1.02 | -0.42 | 3 red (verified) |
| B9GR XBZ4 | Clicker + Missing No. | 1.03 | 2.15 | 3.98 | 6.61 | 0.97 | -0.58 | 3 red |
| B7TJ LB3Z | Mom's Box + Missing No. | 0.87 | 2.57 | 3.80 | 6.23 | 1.13 | 0.41 | 2 soul |
| B7K1 0YAG | Genesis + Missing No. | 1.14 | 3.19 | 3.74 | 7.21 | 1.09 | -0.59 | 1 red + 2 soul |
