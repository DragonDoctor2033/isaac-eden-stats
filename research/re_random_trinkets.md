# Broken Syringe (132), Modeling Clay (166) and Error (75) at Eden's start — v1.9.7.20

Static analysis of isaac-ng.exe (objdump). Code: `rand_trinkets.py`. Nothing here has been checked in game yet.

## When the effects run

* The on-pickup cases in AddTrinket's switch 0x7b6280 are 132 at 0x7b6345 and 166 at 0x7b636f. Both run
  only when `Game+0x26628 >= 2`. That field is NOT the difficulty: difficulty is Game+0x26e68 (Lua
  `Difficulty` getter 0x5a48a0, IsGreedMode 0x6fea40).
  * Game::Start sets Game+0x26628 to 0 (0x6ff178). No code writes a non-zero value to it directly; it is
    compared with 2 in more than 500 places and with 4 in a few.
  * The character starting-trinket grant 0x7c65fb skips AddTrinket when it is >= 2. Cain still gets
    Paper Clip offline, so it is < 2 in a normal run. It is probably the online/net mode
    (log "[New]" / "[Net]" start strings).
  * So the pickup effects do NOT run for Eden.
* The new run is the function that logs "RNG Start Seed ... [New]" (0x6fbf0d). Its order:
  1. Level::Init and the start room (0x74c3f0). The log shows "Room 1.2(Start Room)" and
     "SpawnRNG seed: N" here.
  2. For each player, 0x7c52c0. Eden gets AddTrinket(t, 1) at 0x7c6886, then the items.
  3. `0x9d3c30`, which calls the per-player new-room handler `0x7b1360` (0x9d3c9d).
* So the per-room trinket effects DO run once for the start room, after Eden holds the trinket.
* Modeling Clay has no other code. The only checks of trinket 166 are 0x7b1591 (room handler) and 0x7b0475,
  which re-evaluates all stats for Error/Modeling Clay in another room handler. Nothing checks it in
  EvaluateItems.

## Broken Syringe (132)

Room handler 0x7b145e:
```
if HasTrinket(132): n = 4 / mult (int)
if n == 0 or MT_Random() % n == 0:            # 0x6f5910 = global MT19937, seeded at 0x9c1f30 from a time value
    0x7e4060: s = Next35(trinket RNG 132); id = TABLE[s & 7]
    AddCollectibleEffect(id) (0x945790), temporary for the room
TABLE (0xbd09a0, 0xbd0b40) = 13 The Virus, 14 Roid Rage, 240 Experimental Treatment, 70 Growth Hormones,
                             143 Speed Ball, 345 Synthoil, 493 Adrenaline, 496 Euthanasia
```
* Trinket RNG seeding is in Entity_Player::Init: a = N5(N27^15(start)) (same as the collectible RNGs).
  At 0x75d756, t0 = N5(a), and RNG[j].seed = N7^(j+1)(t0) with shift 35 (vector player+0x177c).
* Nothing draws from RNG 132 before this, because the pickup case is skipped.
* **The effect is predictable; whether it triggers is not.** It triggers 25% of the time for a normal
  trinket and 50% for golden, decided by the global MT.
* EvaluateItems counts collectible effects through 0x946010 for 13, 14, 70, 143, 345, and Adrenaline
  checks the effect. So the item_stats.json entry of the chosen id applies, except Experimental Treatment:
  its stat rolls exist only in AddCollectible, so as an effect it gives nothing.
* Function: `broken_syringe(seed, mult)` returns the collectible id and the trigger chance.

## Modeling Clay (166)

Room handler 0x7b1588:
```
if HasTrinket(166) and room.SpawnSeed (desc +0x5c) != 0:
    rng = RNG(SpawnSeed, shift 55 = (7,17,21) @0xb40124)
    if rng.RandomInt(2 / mult) == 0:            # 50% normal, always when golden
        0x7e4250: seed = rng.Next(); item = ItemPool::GetCollectible(pool for room, seed, ...)  (0x7f43c0 -> 0x73b170)
        player+0x1fb8 = item (held until the next room, removed at 0x7b1544); cache |= item cache flags
```
* The start room is a normal room, so the pool should fall back to the treasure pool (0 normal, 0x10 greed,
  0x7f43ff). This is not checked.
* A filter 0x7e4350 restricts the item types.
* **Whether it triggers is computable from the start room's SpawnSeed** (`modeling_clay(spawn)`).
* **The item is not computable here.** It needs an ItemPool::GetCollectible port, or the native harness,
  with the run's pool state: unlocks from the save, and Eden's two items already removed.

## Error (75)

GetTrinketMultiplier 0x7d4421:
```
for every queried id except 21/64/75:
    e = RNG(current room SpawnSeed, shift 13 = (2,7,25) @0xb3ff2c).RandomInt(189) + 1
    if id == e: result += mult(Error)
```
* A fresh RNG is made each call, so the trinket is fixed per room.
* HasTrinket (0x7798e0, ignoreMods = 0) is just `GetTrinketMultiplier > 0`. So Error-as-X goes through all
  the normal trinket stat code, including HasTrinket-gated effects (Goat Hoof, the bulbs, Equality! in
  player update).
* Exception: the on-pickup effects (Mother's Kiss heal) use the real id and do not run.
* Error's items.xml cache is "all", so stats are re-evaluated on pickup in the start room.
* `error_trinket(spawn) = Next13(spawn) % 189 + 1`.
* The start room SpawnSeed is printed in log.txt ("Room 1.2(Start Room)" followed by
  "SpawnRNG seed: N"; 0x7fb51d prints room desc +0x5c).

**Start room SpawnSeed from the start seed:**
* RoomDescriptor::InitSeeds (0x42cab0, called from the room adder 0x7404d8) gives SpawnSeed =
  N12^2(x).
* x is a draw from the level RNG (shift 35, seeded with the stage seed N27^2(start)).
* In all 11 logged runs, x = draw #j of that RNG with j in {36, 37, 44, 45}. The step of 8 matches extra map
  "generate..." retries; for example, N681 7G49 had 2 generate passes and j = 44.
* So the exact j needs map generation (Level::Init 0x744940 path). The native levelgen of
  isaac-seed-inspector does this, but it targets v1.9.7.17 addresses and would need a port to .20.
  Alternatively, a Python port of the map generator's RNG usage would work.
* Without that: use the log line, or the candidates from `start_spawn_candidates(seed)`.

## Test seeds (normal trinket, items without stat effects)

Broken Syringe: the trigger is 25% per run start (time-seeded MT). If a syringe stat appears, it must be this one:

| seed | items | base spd/dmg/tears | if triggered |
|---|---|---|---|
| LND9 DPY6 | Friend Finder, Spiderbaby | 1.01 / 3.05 / 1.97 | Synthoil: dmg 4.74 |
| RB8W 4P0G | Esau Jr., Akeldama | 1.04 / 4.39 / 2.76 | Roid Rage: spd 1.34 |
| MTPP H4B9 | Mama Mega!, Ghost Pepper | 1.12 / 2.54 / 2.08 | Speed Ball: spd 1.42 |

Error: the candidates depend on j. Read "SpawnRNG seed" after "Room 1.2(Start Room)" in log.txt, then run
`python -I rand_trinkets.py "SEED" --spawn N`.

| seed | items | base | j=36 | j=37 | j=44 | j=45 |
|---|---|---|---|---|---|---|
| LVR3 RG1A | Box of Friends, BBF | 0.99 / 3.67 / 3.26 | Lazy Worm, dmg 4.17 | Lazy Worm, dmg 4.17 | 72 (none) | 49 (none) |
| 7H94 1N3D | Guppy's Head, Mongo Baby | 1.01 / 3.65 / 2.38 | Curved Horn, dmg 5.65 | Goat Hoof, spd 1.16 | Cancer, tears 3.38 | Goat Hoof, spd 1.16 |
| P3PQ CKKK | Teleport!, Mucormycosis | 1.09 / 4.41 / 3.42 | Cancer, tears 4.42 | Hook Worm, tears 3.90 | 95 | 182 |

Modeling Clay: the item is not predicted; only whether it triggers:

| seed | items | triggers if j = 36 / 37 / 44 / 45 |
|---|---|---|
| JZZ8 N6BD | Mine Crafter, Missing No. | no / yes / yes / no |
| DVKR B8M0 | The Nail, Rune Bag | no / yes / yes / yes |
| BMCJ EGJH | Black Hole, Loki's Horns | no / yes / yes / no |
