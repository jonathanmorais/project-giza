# Gabriel's tools on the hauling lane (issue #14)

**Status: provisional, needs human review.** Claim label: Demonstrated (simulated, within the stated bounds). This is a computational test, not evidence of how the pyramid was built.

[Gabriel Correa Soares](../gc/README.md) proposes starting from the builders' tools. This experiment places three of his proposals on the lane of the [construction clock](../construction-clock/README.md) and compares them with eight crews that pull their sleds and take turns at the bays:

1. **Drums.** Four people turn a winding drum. Drums stand in series along the lane and hand each sled to the next.
2. **Paired levers.** Rigs of two drums and eight people raise the block up the face, 65 cm per stroke. Nothing returns down the lane.
3. **Small pyramids first.** Crews haul as before, but teams build separate piles and fill the lanes between them later.

Placing drums in series, and levers in a chain up the face, are arrangements made for this test. They are not Gabriel's own plans, and the workshop's dimensions are partly the project's.

![Replay of the four cases](replay.png)

## Results

1. **Drums match the crews only if they reset quickly.** With about the same number of people they tie when a reset takes one minute, and fall behind at two.
2. **Levers need faster resets still.** They tie with no reset time and fall behind at one minute.
3. **Small pyramids cost little extra labor, but need more setting teams.** Eight teams keep pace with level courses in most cases. Four do not.
4. **Reset time is the measurement that matters.** Nobody has timed it for these rigs.

Loads per eight-hour shift, out of 60 dispatched, with about 312 people hauling. Bays for the crews are at 100 m.

| Reset between loads | 8 crews | Drums | Levers |
|---|---:|---:|---:|
| None | 60 | 60 | 60 |
| 1 min | 60 | 60 | 50 |
| 2 min | 60 | 55 | 38 |
| 3 min | 60 | 49 | 30 |
| 5 min | 60 | 40 | 22 |

The drum line has 68 drums and 294 to 328 people, counting those with empty sleds. Reset time does not apply to the crews. With a 10% spread in times the crews fall to 55, and drums deliver 60, 57, 52, 47 and 39.

## Under stress

Medians of 20 seeds where times vary. Resets take two minutes, as in the workshop's timing sensitivity, except in the hard case.

| Case | 8 crews | Drums | Levers |
|---|---:|---:|---:|
| Exact times | 60 | 55 | 38 |
| Times spread by 10% | 55 | 52 | 36 |
| Times spread by 20% | 50 | 48 | 32 |
| Fatigue, cool | 59 | 51 | 35 |
| Fatigue, 25 °C WBGT | 51 | 43 | 30 |
| Friction 0.3 instead of 0.2 | 48 | 49 | 38 |
| One stage shut for 60 min | 55 | 48 | 34 |
| Irregular quarry | 60 | 55 | 38 |
| Middle case | 46.5 | 44 | 31 |
| Hard case, 5 min reset | 28 | 22 | 12 |

- **Friction favors the tools.** At 0.3 each crew needs 52 people instead of 39, so 312 people make six crews. A drum winds more slowly. Levers do not slide the block at all.
- **A stoppage hurts a chain more.** Every load passes every station, and the crews have more slack.
- The middle and hard cases follow the [stress runs](../construction-clock/README.md#under-stress): slower work, fatigue, spread and an irregular quarry together. `compare.py` lists every input.

## People needed to keep the interval

Fewest people that deliver at least 57 of 60 loads, with exact times:

| Reset | Drums | Levers | Hodges's lever |
|---|---:|---:|---:|
| None | 228 | 256 | 240 |
| 1 min | 264 | 360 | 300 |
| 2 min | 322 | 472 | 366 |
| 3 min | 400 | 576 | 432 |
| 5 min | 566 | 784 | 564 |

Eight crews need 312. Hodges's lever is a control, not Gabriel's rig: six people raised 2.5 t by 813 mm in 200 s and moved it sideways in 20 s, as reported by [De Haan 2009](https://www.leatherandshoes.nl/wp-content/uploads/2020/12/De_Haan_2009_6_2.pdf), p. 6.

**The winding radius matters.** These runs use 20 cm. At the 5 cm used for the lift in the workshop, a stroke takes 9.46 minutes, 312 people raise 14 loads per shift, and keeping the interval takes 1,232 people on two lines at a two-minute reset. The larger radius asks 113 N of each person, still under the 200 N limit.

**The first load takes most of a day.** A sled needs 7.7 hours to pass 68 drums, against 41 minutes with a crew. The tables therefore count a shift in a continuous run, with loads left on the way overnight. Whether drums and levers can hold a load that long is untested.

## Small pyramids

Hauling is the same as for the crews, so the difference lies in setting. A block for a pile must climb from the terrace to its level, which is added to its setting time. Eight teams of eight people work in both cases, at the terrace of six piles per side near 73.3 m.

| Case | Level courses | Small pyramids |
|---|---:|---:|
| Exact times | 60 | 61 |
| Times spread by 10% | 55 | 55 |
| Times spread by 20% | 51 | 49.5 |
| Fatigue, 25 °C WBGT | 52 | 52 |
| Middle case | 47 | 45 |
| Hard case, 5 min reset | 29 | 28 |

Differences of one or two blocks are noise, since a count can include blocks unloaded in the shift before. At a five-minute reset the piles fall to 48.

- **More teams while the piles rise.** At 30 minutes per block, level courses occupy about four teams and the pile phase about seven or eight. See [stages.csv](stages.csv).
- **Little extra labor overall.** Lifting inside the piles adds about 75 person-minutes per block averaged over the whole model. Hauling by eight crews takes about 2,500.
- **Access is tight only near the top.** Each lane between piles is taken to admit one team at each end. That leaves enough entrances until two piles per side remain, above about 119 m.
- About 65% of the blocks are infill and need no extra lift here. Moving them along the narrowing lanes is not costed.

## Inputs

| Input | Value | Basis |
|---|---|---|
| Block, sled, friction | 2,500 kg, 150 kg, 0.20 | [Workshop](../gc/README.md), EXP-GC-01 |
| Effort, walking speed on the drum | At most 200 N each, 0.4 m/s | Same |
| Drum | Four people, 3 m handles, 75% efficiency, 20 cm radius | Same; 20 cm is its upper case |
| Lever stroke | 65 cm, 3.785 m of rope, two drums of four | Same, EXP-GC-02 |
| Reset | 0–10 min, 2 min in the stress table | Workshop timing sensitivity. **Not measured** |
| Crew | 39 people at 200 N on a 10% grade, 0.30 m/s | Force from the workshop, speed from the clock |
| Sleds coming down | Two people each, at the busiest moment | Assumption |
| Pile and infill blocks | [masonry.csv](../gc/masonry.csv) | EXP-GC-04 |
| Setting | 30 min per block, teams of eight | Assumption |

## Limits

- One lane to 73.3 m. Anchors, rope strength, footing and frame stability are not tested, and neither is room for a walking circle of about 6 m at every drum, about 11 m apart.
- Handing a load from one station to the next is instant. That favors the tools.
- Empty sleds may pass while a drum resets. That favors the drums.
- Levers use 113 equal strokes. Real courses need partial strokes and a sideways move at each step, so the true count is higher.
- Setup, moving the rigs upward as the pyramid grows, building the ramp and the levers' supply at the base are not costed.
- The buried capstan proposed by [Igor Marinelli](../gc/capstan.md) would share the drum results if it turned at the same speed. Its support in sand is untested.

What would change these results: a timed reset, a timed hand-off between stations, or a measured hauling speed on a comparable slope.

## Reproduce

Python 3.12 or later, standard library only. From this directory:

```sh
python3 compare.py --check
python3 -m unittest test_tools
```

The four cases are in the scenario list of [`web/replay.html`](../../web/replay.html), marked "Tools". Each log is the last shift of a five-shift run with a 10% spread and one seed, so its count can differ from the median. Loads waiting at the base include those left from earlier shifts.

All rows are in [results.csv](results.csv) and [workforce.csv](workforce.csv).

**Disclosure.** Claude, an AI model by Anthropic, wrote the code and this report and ran the checks. This is not a blind or human replication under the [research charter](../../RESEARCH_CHARTER.md). Code Apache-2.0; prose and data CC BY 4.0, per [LICENSING.md](../../LICENSING.md).
