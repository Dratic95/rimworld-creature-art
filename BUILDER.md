# Creature builder: make your own base

For every monster, and for every animal no guide fits. You write a small recipe (JSON), `creature_builder.py` turns it into a grey base with matching front, side and back views, checks it, and writes the painting prompt. Any body can be built; the camera, outline and proportions stay RimWorld's.

`TOOL` below = `uv run SKILL/scripts/creature_builder.py`. `SKILL` is the folder this file is in. It needs no other setup.

## Steps
1. **`TOOL ideas`** rolls three very different body plans. Keep what fits the request; the request always wins.
2. **Write three small recipes** (5 to 10 parts each) that differ in the *line of the body*, not only in horns and spikes. A new name on a beast, serpent or ogre body is not a new creature.
3. **`TOOL sketch A.json B.json C.json --out sketch.png`** and look: black shapes only. Which one would you recognise at 64 pixels? Take that one. `TOO SIMILAR` = change the body line.
4. **`TOOL build A.json --out DIR`** writes `NAME_base.png`, `NAME_prompt.txt`, `NAME_avoid.txt`. Add `--green` for pink, purple or magenta creatures. Look at the base; fix every `FAIL`, read every `WARN`, repeat. This costs nothing.
5. **Paint**: `NAME_prompt.txt` word for word, `NAME_avoid.txt` as the avoid text, `NAME_base.png` as the only reference picture, 21:9.
6. **`TOOL compare A.json SHEET.png`** says which views left the base. `LOOK` = check it by eye.
7. Finish with `creature_tool.py finish` (add `--mirror off` if any part is `"one"` or a `swarm`; the symmetry FAIL is then expected).

`TOOL parts [WORD]` lists the ready-made parts. The finished recipes in `recipes/` show every technique; open the nearest one, but do not hand in a copy.

## The two rules that decide the quality
**1. A label names a real thing.** The painter designs what it recognises and traces what it does not. Same base, same prompt, only the labels changed:
| Traced, looked like a toy | Drawn as a finished creature |
|---|---|
| small low head | small troll head with a heavy brow and a jutting underbite |
| tufts of moss on the shoulders | shaggy mantle of hanging moss over the shoulders |
| tall bony back sail | tall back sail of skin stretched between bony rays |
| one gigantic claw | one gigantic crab claw with two thick jagged fingers |
| gigantic swollen sack | gigantic swollen termite queen abdomen in overlapping bands |

Label every part that matters, the main body too. Same label on several parts = one feature.

**2. No arms, legs or feet unless the creature needs them.** RimWorld creatures almost never have separate limbs; the body just ends. Say how in `ends`. When limbs do matter (four-armed demon, gorilla), use the kits `arm`, `tucked_arm`, `leg`, `bug_leg` with `"mirror": true`; the prompt then asks for exactly that many. Limbs you shape yourself need `"limb": "leg"` or `"limb": "arm"`, or the prompt forbids them (the tool refuses words like "legs" without such a part). Everything else (blades, tentacles, claws, fins, wings) is not a limb and is always fine.

## A recipe
```json
{
 "name": "PitCobra", "camera": "mid", "look": "a pit cobra, a giant snake on stacked coils with a spread hood", "ends": "stacked coils",
 "parts": [
  {"id": "body", "shape": "tube", "thick": [0.05, 0.17, 0.2, 0.19], "path": "coil", "turns": 2.4, "radius": 0.55, "height": 0.55, "place": [0, 0, 0.2], "label": "stacked coils", "paint": "plain dull teal"},
  {"id": "neck", "shape": "tube", "thick": [0.2, 0.17, 0.13], "path": [[0,0,0], [0.35,0,-0.15], [0.75,0,0.05], [0.95,0,0.2]], "place": [-0.05, 0, 0.55], "aim": [0.15, 0, 1]},
  {"id": "hood", "kit": "hood", "attach": {"to": "neck", "at": 0.35, "around": 0}, "aim": [0.05, 0, 1], "sink": 0.02, "label": "wide neck hood"},
  {"id": "head", "kit": "snake_head", "attach": {"to": "neck", "at": 1}, "aim": [1, 0, -0.15], "sink": 0.05, "label": "flat arrow head"}
 ]
}
```
**Space:** x = forward, y = to the side, z = up. A whole body is about 1 to 2 long. Every part starts at its own origin and grows along its own x, the way it is aimed; its own z then points as far up as it can (on a part aimed straight up: to the back, so a path point with +z leans backward). `roll` turns it about its own x.

| Recipe setting | |
|---|---|
| `name` | file name |
| `camera` | `high` (default; back stacked above a low head: anything long or low), `mid` (raised or round bodies), `upright` (standing columns, ogres, golems) or degrees |
| `look` | one line: what it is, its big idea |
| `ends` | how the body ends, since it has no feet: "a round sagging belly" |
| `mood` | `sharp` (default) or `soft` |
| `eyes`, `avoid`, `weapon` | eye shape in words; extra words for the avoid text; a held weapon |
| `like` | names it is allowed to resemble (a family of creatures) |
| `shorten` | how much long bodies are squeezed in front and back view, 0 to 1; rarely needed |

## Shapes
| `shape` | Settings |
|---|---|
| `lump` | egg: `dims` [length, width, height] |
| `tube` | `thick` one radius or a list along the tube; `length` or `path`: a list of points, or `arc` (`length`, `turn`), `ring` (`turn` 300), `wave` / `snake` (`wave`, `waves`), `coil` (`turns`, `radius`, `height`); `cut: true` gives a flat start (stumps, cloth hems) |
| `block` | hard edges: `dims`, `form` = `box`, `spike`, `wedge`, `plate`, `gem`, `rock` (`seed`), `taper`; or your own `corners` [[x,y,z], ...]; `bevel` rounds them |
| `sheet` | thin outline lying flat (wings, fins, claws): `outline` [[x,y], ...], `thick`, `puff` for a swollen middle, `sag`, `smooth` |
| `drawn` | the same outline standing upright in the side view (sails, head profiles, jaws): `outline` [[x,z], ...] |
| `eye` | `r`; attach to the head |

Any shape also takes `size`, `bend` and `twist` (degrees), `flat` (0 to 1, squashes the height).

## Placing
| Setting | |
|---|---|
| `place` | [x, y, z] in the world; for the first part and floating parts |
| `attach` | `{"to": id, "at": 0..1 along it, "around": degrees, "shift": [x,y,z]}`. `around` 0 = top (front on an upright body), 90 = side, 180 = underneath (back on an upright body), or `outer` / `inner` of a curve. Without `around`, `at` 1 or 0 = the tip |
| `aim` | `out` (default), `along`, `forward`, `back`, `up`, `down`, `side`, or [x, y, z]; then `tilt` (forward) and `raise` (up) in degrees, `roll` |
| `sink` | how deep it sits in its host; more = grown together |
| `join: "melt"` | no line between the two: one skin |
| `mirror: true` | a pair, left and right. Parts attached to it are paired too |
| `one: true` | on one side only, on purpose. Any part off the middle needs `mirror` or `one`, or the recipe is refused |
| `spread` | pushes a pair apart |
| `repeat` | `{"on": id, "from": 0, "to": 1, "count": 5, "around": 0, "size": [0.6, 1]}` a row along a body |
| `ring` | `{"on": id, "at": 0.5, "count": 8, "from": 0, "to": 360}` around a body, same degrees as `around`. On a lying body the part around 180 hangs underneath and reads as feet: use `"from": -100, "to": 100` |
| `swarm` | `{"count": 14, "box": [1.6,1.8,1.8], "size": [0.6,1.2], "seed": 4}` with `place`, `aim: "any"`, `floating: true` |
| `carve: true` | cuts the shape out: mouths, holes |
| `floating: true` | may hang loose |
| `face`, `front` | belongs to the head (grows a little in the front view); mouth part, never drawn from behind |
| `paint` | "plain dull teal": one flat colour per part |

**Ready-made parts:** `{"id": "h", "kit": "horn", "size": 1.2, "attach": ...}`. Give the kit any setting of its main piece directly. Change the others with `"with": {"eye": {"r": 0.06}}` (any shape setting works); attach to one with `"to": "h.piece"`. `TOOL parts` shows the piece names, main piece first.

## Recipes to learn from
| Recipe | Shows |
|---|---|
| `WheelWorm` | a ring body, thorns on the outer side |
| `TriHydra` | three necks melted into one body |
| `CairnGolem`, `MaulCrab` | lopsided on purpose |
| `ShardSwarm` | many loose pieces |
| `RibHaunt`, `Maw` | hollow bodies, carving |
| `TowerSnail`, `BroodSack` | weight at the back |
| `VeilWidow`, `RootHorror`, `BogBell` | no head shape at all, cloth, roots, skirts |
| `FourArmDemon`, `MossOgre` | real arms |

## When something is off
- **Checks pass but it looks dull:** the checks only find mistakes. Ask of each view: would you know it from its black shape? Stuck-on balls read as ears or knobs, a full ring at the bottom as a hat brim, a plain egg as nothing. Give children and growths their own outline (small spikes, tails, drips).
- **"closest earlier body 0.42":** 0 = nothing alike, 0.58 = refused.
- **"cannot be seen" / "too small":** move it to the outline or make it bigger. Details that do not change the outline vanish at game size.
- **"plain blob":** let one thing break the outline in that view.
- **"looks as if it stands on legs":** two things stick out below. Merge or shorten them, unless it is a spiky or loose body.
- **Painted too plainly:** better labels first (rule 1), then paint again. Do not add "detailed" or "epic".
- **One wrong view:** one edit on the sheet, one fix: "In the RIGHT view only: ... Change nothing else".
- **Two failures:** change the base, not the dice.

**What to expect** (25 odd bodies, 43 paintings at the cheapest quality, 2026-12-28): every body kept its build in all three views and no unwanted limbs appeared. With good labels about half are ready at once and nearly all after one repair. Weak spots: thin parts pointing at the viewer (tails, a big claw in the side view), a second tail in the front view of winged bodies, many small bones close together (the finishing check calls that too detailed).
