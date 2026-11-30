# Trinkets that change Eden's start stats — isaac-ng.exe v1.9.7.20

Static analysis of isaac-ng.exe on disk (image base 0x400000, sha1 7d4a381c..., version string v1.9.7.20),
mingw objdump + float constants read from the file. The data is in `trinket_stats.json`. The names come
from `extracted_resources/resources/items.xml` and the English column of `stringtable.sta`: 188 trinkets,
ids 1..189, and id 47 does not exist.

## Helpers

| what | VA |
|---|---|
| EvaluateItems (cache-flag sections) | 0x76b7e0 |
| HasCollectible(id, ignoreMods) | 0x778ad0 |
| HasTrinket(id, ignoreMods): slots player+0x16c0 (& 0x7fff), 2 slots with Mom's Purse 139 / Belly Button 458 | 0x7798e0 |
| GetTrinketMultiplier(id): +1 per held copy, +1 more if golden (0x8000), +1 if Mom's Box 439 and >0; Rainbow Worm / Error / Mysterious Paper hooks | 0x7d42c0 |
| TemporaryEffects: HasTrinketEffect 0x945be0, GetTrinketEffectNum 0x946040 (type 2) | |
| AddTrinket(id, firstTime) | 0x77a0c0 |
| on-pickup switch (id-7, byte table 0x7b6460, jump table 0x7b6428) | 0x7b6280 |
| Eden trinket: GetTrinket 0x73b830 then AddTrinket(t, 1) | 0x7c6886 |
| active-bulb flags: vibrant [ebp-0x47a] = charge >= max, dim [ebp-0x47b] = player+0x1588 == 0 (both need max charge > 0) | 0x76bdbe..0x76be02 |

Golden: every amount below is multiplied by GetTrinketMultiplier, so a golden trinket gives 2x. If Eden's
passive is Mom's Box (439), the multiplier also gets +1. This can happen: Mom's Box plus a trinket is 2x,
and Mom's Box plus a golden trinket is 3x.

## Stat trinkets (all Eden-eligible)

| id | name | effect (x mult) | channel | address |
|---|---|---|---|---|
| 10 | Wiggle Worm | +0.4 | tears_up | 0x76c75a, 0.4 @0xbcf470 |
| 11 | Ring Worm | +0.4 | tears_up | 0x76c74b |
| 26 | Hook Worm | +0.4 (+range) | tears_up | 0x76c73c |
| 96 | Ouroboros Worm | +0.4 (+range) | tears_up | 0x76c72d |
| 35 | Curved Horn | +2.0 | damage_flat (after sqrt, before multipliers) | 0x76ed4c |
| 37 | Goat Hoof | +0.15 | speed_flat | 0x771285, 0.15 @0xbcf340 |
| 39 | Cancer | +1.0 tears/s | tears_flat | 0x76ce95 |
| 66 | Lazy Worm | +0.5 dmg, -0.5 shot speed | **damage_post** (after multipliers and Crown) | 0x76f47d, 0x76fc20 |
| 80 | Black Feather | +0.5 per evil item | damage_ups | 0x76e828..0x76e970 |
| 100 | Vibrant Bulb | +0.25 spd, +0.2 tears up, +0.5 dmg up | speed_flat / tears_up / damage_ups | 0x771219, 0x76c931, 0x76df91 |
| 101 | Dim Bulb | +0.5 spd, +0.5 tears up, +1.5 dmg up | speed_flat / tears_up / damage_ups | 0x7711d9, 0x76c8e5, 0x76df51 |
| 103 | Equality! | +2.0 tears/s | tears_flat | 0x76d059 (effect added in player update 0x78b974) |
| 92 | Cracked Crown | stats above base x(1+0.2 mult) | special | 0x76b948 |
| 156 | Mother's Kiss | +1 heart container, filled | maxhearts +2, red +2 (half hearts) | 0x7b6322, 0x7d6f70 |

Conditions:
* **Vibrant Bulb** needs active slot 0 with max charge > 0 and charge >= max. Eden's active is added with
  charge -1, which becomes the config's initcharge if it has one, otherwise the max charge (0x767428,
  0x799e70). So the condition is true for almost every Eden active. It is false for actives with
  maxcharges 0 and for Eden's Soul 490, Alabaster Box 585, Larynx 611, Everything Jar 720 and Berserk! 704.
* **Dim Bulb** needs max charge > 0 and charge 0. For Eden this holds only with Eden's Soul or Alabaster Box.
* **Black Feather** counts collectibles 79, 80, 215, 216, 230, 260, 262, 339, 344, 654 plus the multipliers
  of Black Lipstick 17 and Daemon's Tail 22 (Eden cannot hold those with Black Feather). The result is
  0.5 x count x mult.
* **Equality!** needs coins == bombs == keys. When Eden has no pickup roll (0/0/0) and no start item that
  gives consumables, it is active from the first update frame.
* **Cracked Crown** uses f = 1 + 0.2 x mult; the x0.75 for player type 0x24 does not apply to Eden.
  * Speed: if speed > 1, speed += (speed-1)(f-1). This runs after all speed adds (0x7715e0).
  * Tears: if tears > 30/11, tears += (tears-30/11)(f-1). This runs right after the fire-delay formula,
    before the flat tears/s sum (0x76cc94).
  * Damage: if damage > 3.5, damage += (damage-3.5)(f-1). This runs after all damage multipliers and
    before Lazy Worm (0x76f413).
* **Mother's Kiss**: on pickup with firstTime = 1, 0x7d7000 updates the extra containers (+mult) and
  AddHearts(2 x golden) fills them. Golden gives 2 filled containers.

Random or not modelled:
* **Rainbow Worm 64** copies one worm at a time: table[(frame/90) % 10] @0xb8fee0 = Pulse, Ring, Tape,
  Whip, Wiggle, Flat, Hook, Lazy, Ouroboros, Brain. The stat changes every 3 s. Frames 0-89 are Pulse
  Worm, which has no stat.
* **Error 75** acts as trinket RandomInt(189)+1, rolled from the room seed.
* **Broken Syringe 132** and **Modeling Clay 166** have random pickup effects (0x7b6345, 0x7b636f), which
  run only when Game+0x26628 >= 2.

No other trinket gives hearts on pickup: Mother's Kiss is the only case in the pickup switch that touches
hearts. No trinket gives soul or black hearts at the start.

Without a start-time effect: Azazel's Stump (room clear), Bat Wing, Red Patch, Samson's Lock, and the luck,
range or shot-speed-only trinkets (Lucky Toe, Whip Worm, Tape Worm). Perfection 145 is not Eden-eligible.
The wiki candidate list (https://bindingofisaacrebirth.wiki.gg/wiki/Trinkets) matches the exe list.

## Side finding: Purity red

At 0x76e9a9, Purity red (+4.0) is added to player+0x1474 BEFORE `3.5*sqrt(1+1.2*x)` (0x76ea27). That
makes it a damage-up (damage_ups 4), not flat damage as re_zodiac_purity.md assumed. Damage ups run up to
0x76ea27. Then come the formula, the character multiplier (table 0xb900f8), the Eden offset (+0x1554,
0x76ebe5), the ET counter, the clamp (0x76ed06), the flat adds (Curved Horn), the item multipliers, the
Crown, and finally Lazy Worm.

## Test seeds (normal trinket, active and passive without stat effects in item_stats.json)

The predicted HUD uses `eden_stats.final_stats` plus the trinket's channel.

| seed | trinket | items | base spd/dmg/tears | predicted |
|---|---|---|---|---|
| CDFA LQR7 | Curved Horn 35 | Guppy's Paw, Lil Dumpy | 1.13 / 4.36 / 3.26 | dmg 6.36 |
| TPCC X46Q | Goat Hoof 37 | Smelter, Immaculate Conception | 0.89 / 3.03 / 2.05 | spd 1.04 |
| 2YME CK2F | Cancer 39 | Urn of Souls, 4.5 Volt | 0.91 / 4.07 / 2.65 | tears 3.65 |
| TP31 ZYLV | Wiggle Worm 10 | Black Hole, Marbles | 1.06 / 3.04 / 3.10 | tears 3.53 |
| N681 7G49 | Mother's Kiss 156 | Metronome, Jaw Bone | red 2, soul 2 | red 4 (2 full containers), stats unchanged |
| 9MMJ H6B2 | Lazy Worm 66 | The Bean, Humbleing Bundle | 1.03 / 3.04 / 2.69 | dmg 3.54 |
| KR6M ZXJJ | Equality! 103 | Decap Attack, Spider Bite (0/0/0 pickups) | 0.87 / 4.32 / 2.55 | tears 4.55 |

## Not verified

Nothing here has been checked in game. All amounts come from the code. These points are read but not traced to
the end: Black Feather's evil-item list, Equality! being active on the first HUD frame, the Rainbow Worm
frame counter at the start, and the order of Mother's Kiss heal versus container.
