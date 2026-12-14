# Floor-1 curses from the run seed (v1.9.7.20)

Code: `rand_curses.py` (`stage_seed`, `curse_chance`, `roll_curse`, `floor1_curses`, `read_save`, self-test in `__main__`).
Static analysis only: `objdump -d -M intel` of isaac-ng.exe v1.9.7.20 (J514). No process access.

## Addresses (v1.9.7.20)
| what | VA | note |
|---|---|---|
| Level::Init, stage-seed load | 0x74c644..0x74c698 | `Seeds(Game+0x1bb84)+0x18+4*min(stage,13)` -> Level RNG +0x182d4 (shift 0xb40034 = (5,9,7) = index 35) and RNG2 +0x182e4 (0xb3fea8 = (1,5,19) = index 2) |
| Level RNG Next #1 | 0x74c6cb | unconditional |
| 0x757850 / 0x73ffd0 / 0x74da50 | 0x74c700..0x74c717 | 0x757850 only in challenge 44; none of them draws the level RNG (GT 45/45 with exactly 2 Nexts) |
| log "Level::Init m_Stage %d, m_StageType %d Seed %u" | 0x74c724 (fmt 0xb8ea48) | prints the stage seed |
| Level RNG Next #2 | 0x74c757 | unconditional |
| curse chance | 0x74c86e..0x74c93e | see below |
| skip: stage 13, or stage 1-6 with game flag 48 (Game+0x2655c & 0x10000, backwards path) | 0x74c940..0x74c964 | |
| RNG copy for the roll | 0x74c96a | local copy of Level RNG (also later used for hard-mode extra rooms, see seed-inspector notes) |
| Black Candle | 0x74c997 | `0x9d6060(260, players, 1)` any player has it -> no roll |
| daily modifier 0x12 | 0x74c9b8 | Game+0x26adc == 0x12 -> no roll |
| RandomInt(chance) | 0x74c9cb -> 0x7f1480 | `Next() % n`; != 0 -> no curse |
| pick | 0x74c9f6..0x74ca2e | `Next() % 6`, jump table 0x74d96c |
| MC_POST_CURSE_EVAL | 0x74caca -> 0x86e400 | mods only |
| daily modifier 0x25 | 0x74caff | curses \|= 0x4c (Lost, Unknown, Blind) |
| challenge curses | 0x74cb0c..0x74cba6 | challenge table (Manager+0x2a934, 0xa4 per entry): \|= +0x84, &= ~+0x88; Labyrinth removed if not allowed (as 0x73ff40) |
| no Darkness | 0x74cba9 | stage 9 or victory laps Game+0x26c14 >= 3 |
| Labyrinth allowed | 0x73ff40 | challenge != 44 && stage odd && stage < 8 && difficulty not 2/3 |
| IsGreedMode | 0x6fea40 | Game+0x26e68 (difficulty) in {2,3} |
| log strings | 0xb8ea2c Labyrinth, 0xb8ea8c Lost, 0xb8ea78 Darkness, 0xb8eae0 Unknown, 0xb8ead0 Maze, 0xb8eb14 Blind | printed by the roll (logger 0xa2ac20) |

Game = `*(0xc9a5f8)`, Manager = `*(0xc9b194)`; PGD at Manager+0x14 (achievements byte[PGD+0x38+id] -> Manager+0x4c+id;
counters u32[PGD+0x2bc+4*i] -> Manager+0x2d0+4*i). Difficulty Game+0x26e68 (0 normal, 1 hard, 2 greed, 3 greedier;
set by Game::Start, 0x6fe0ac).

## Decompiled logic
```
s = Seeds.stage_seed[min(stage,13)]          # run seed -> Next(shift 27) x (stage+1)
lvl = RNG(s, 35); lvl.Next(); lvl.Next()
hard = difficulty == 1
n = hard ? 40 : 80
if ach[4] or SPECIAL:  n = hard ? 20 : 30         # SPECIAL = Manager+8 == 2 && (Game+0x26ad0 > 0 || Game+0x26599)
if ach[33] or SPECIAL: n = hard ? 6 : 10           #   (daily-run state; false for normal runs)
if PGD.counter[11] /*ISAAC_KILLS*/ or Game+0x26ad0: n = hard ? 3 : 5
if stage == 1 and not (ach[33] or SPECIAL): n = 0
if stage == 13 or (1 <= stage <= 6 and flag48): curses = 0; skip
curses = 0; r = copy(lvl)
if n > 0 and no player has Black Candle and daily_mod != 0x12:
    if r.RandomInt(n) == 0:
        switch r.Next() % 6:
          0: Labyrinth if LabyrinthAllowed(stage)       # not greed, odd stage < 8
          1: Lost      if not greed and challenge != 44
          2: Darkness
          3: Unknown
          4: Maze      if not greed
          5: Blind     if Game+0x26ad0 == 0
        (a refused pick gives no curse; there is no reroll)
    curses = MC_POST_CURSE_EVAL(curses)
if daily_mod == 0x25: curses |= Lost|Unknown|Blind
challenge add/remove masks; Darkness off on stage 9 / 3+ victory laps
```
Curse of the Cursed (0x10) and Giant (0x80) are never rolled here (challenges/mods only).

Floor 1 of a normal new run therefore needs: achievement 33 unlocked, otherwise no curse at all. Then
chance 1/5 normal, 1/3 hard with Isaac killed at least once (counter 11), else 1/10 normal, 1/6 hard. Greed/greedier
use the normal chances; picks 0, 1, 4 (Labyrinth, Lost, Maze) give no curse there. Black Candle cannot matter on a
fresh run: starting items (Eden's too) are given after Level::Init(1) (re_et_missingno.md). Achievement 4 only
matters for stages > 1 without achievement 33.

## Stage seed
`stage_seed(run, k) = Next^(k+1)(run)` with the Seeds shift index 27 = (3,23,25) (edencore SH_SEEDS). Checked on the 5
v1.9.7.20 pairs from the task (5/5) and on all 52 new runs in the ground-truth logs (52/52).

## Evidence
- `isaac-seed-inspector/groundtruth/*.txt` (v1.9.7.17, save slot 1 = 641 achievements, Isaac killed; difficulty from
  the mod's `[GT] RUN ... difficulty=` line; logged curse from the "Curse of ..." lines after the floor-1
  Level::Init line): **45/45** exact masks (34 none, 5 Darkness, 3 Labyrinth, 2 Unknown, 1 Blind; normal and hard).
  Changing the number of level-RNG Nexts before the roll (0,1,3,4,5) gives 25-31/45; only 2 matches.
  Slot-2 plan runs (6) and the one run without difficulty: logged none, predicted none under every assumption.
- User sheet `tests/sheet_2026-11-30.csv` (v1.9.7.20, slot 1, Health "?" = Unknown): **59/59 when played as Hard**,
  55/59 as Normal. Trying every chance n = 1..20 with the same RNG: only n = 3 (hard + Isaac killed) gives 59/59,
  others 55-57. So those runs were most likely on Hard (the game never logs the difficulty).
- The save in Steam userdata: slot 1 has 641 achievements incl. 33 and counter 11 = 72; slot 2 has 0 (fresh).

## For a log watcher
- Simplest and exact: log.txt prints the rolled curse right after `Level::Init m_Stage 1, m_StageType N Seed S`
  ("Curse of the Unknown" etc.), before the run is playable. Only the challenge / daily / mod adjustments are not logged.
- Prediction inputs: run seed (`RNG Start Seed: XXXX XXXX (N) [New, slot]`), save slot (same line) ->
  `read_save(slot)` for achievement 33 and counter 11, difficulty (not in log.txt; needs the user or a guess:
  if the log shows a curse, the difficulty whose prediction matches it can be inferred).
