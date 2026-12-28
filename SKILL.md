---
name: rimworld-creature-art
description: Draw monster, animal and creature textures in the real RimWorld art style (south, east and north views, ready for a mod) with an AI image generator. Use whenever someone wants RimWorld creature, monster, beast, animal, boss, insect, dragon or pawn-kind art, sprites or textures, wants existing creature art redone in RimWorld style, or asks why a creature texture does not look like RimWorld. Not for items, icons, apparel or buildings.
---

# RimWorld creature art

One picture gives all three views. A grey base fixes the camera and the body, a fixed prompt fixes the style, and a script fixes what image models get wrong. Do not skip any of the three.

`SKILL` below means this skill's folder. See `examples/showcase.png` for the target look.

## What makes it RimWorld
Measured on 367 real creatures (vanilla, DLCs, Poupun, Dark Ages, Kenshi, Vanilla Animals Expanded):
- **High camera.** In the front view the back is stacked above a low-set head, tail at the very top. Upright monsters are the exception: head on top, pear body, arms at the sides, stub feet.
- **Almost no legs.** Bumps on the bottom edge of a low-hanging body.
- **One thick, even, black ring** around the silhouette; few, thinner inner lines.
- **Front and back mirror-symmetrical, lit from straight above.** Never lit from the top-left.
- **A few big shapes, plain matte fills, one hard shadow**, big masses fading softly darker downward. Muted, mid-dark colours. Small black eyes.

## Workflow

### 1. Get a base
**Monsters, bosses, made-up creatures, anything unusual: build your own base.** Read `SKILL/BUILDER.md`: you put a body together from shapes and ready-made parts, and the tool draws the base and writes the painting prompt. This is the normal way; the guides below give every creature the same few bodies. After building, go on with step 4.

**Ordinary animals: pick a guide.** Then follow steps 2 and 3.

**No arms, legs or feet by default** in either way. Give a creature limbs only when they matter to what it is.

| Guide (`SKILL/guides/`) | For |
|---|---|
| `guide_beast` | wolves, cats, bears, boars: four legs, low head |
| `guide_tall` | deer, horses, long necks: head above the chest |
| `guide_winged` | dragons, bats, winged beasts: bat wings swept back toward the tail |
| `guide_serpent` | lizards, crocodiles, salamanders, long low bodies |
| `guide_insect` | insects, spiders, crabs, shelled crawlers |
| `guide_brute` | ogres, ghouls, golems, demons: upright on two feet |
| `guide_mass` | slimes, flesh heaps, legless blobs, toads |
| `guide_bird` | birds with folded feathered wings, head up |
| `guide_twotail` | four legs and two tails |
| `guide_threehead` | four legs and three heads |
| `guide_sixleg` | six stub legs, broad armoured bodies |
| `guide_shell` | tortoises, turtles, armadillos: a domed shell with the head peeking out |
| `guide_coil` | cobras, giant snakes: stacked coils, raised neck |
| `guide_crawler` | centipedes, larvae, worms: stacked body rings |
| `guide_longbird` | ostriches, flamingos, herons, swans |
| `guide_floater` | wraiths, spirits, hovering machines: arms, no legs |
| `guide_scorpion` | scorpions: pincers in front, tail curled over the back |
| `guide_pawn` | people-like creatures in the style of a colonist: big head on a plain body, no arms or legs (goblins, raiders, cultists) |

Use the `_green` file, and green in the prompt, when the creature is pink, purple or magenta. Never use green for a green creature.

**Held weapon:** add a line `THE FRONT VIEW MUST CLEARLY SHOW: the [weapon] held upright in the fist on the left side of the picture.`, say "short" and "close to the body" so it stays inside the picture, name it in the side and back lines too, end the STYLE part with "left-right symmetrical except for the weapon" and finish with `--mirror off` (the symmetry FAIL is then expected). Weapons and horns are what the model forgets most.

The model copies the guide's shapes. If no guide fits, use the builder; arguing with a guide in the prompt does not work.

### 2. Describe the creature
- Open with what it is, then 4 to 6 big features. At least two must change the outline: horns, mane, spines, tusks, ears, plates.
- Give every part a plain colour: "plain dull grey-green hide, pale sand-coloured horns".
- Avoid dirt words (rust, even as a colour: say "brick red"; cave, weathered, tattered, rotten): they bring grain and grime. Avoid "lean", "wolf-like", "muscular": they bring long legs and muscles.
- Fur, feathers, moss: "a few large pointed tufts".
- Texture words bring texture: say "smooth plain hide", never "scales" or "bark" (add `scale pattern` or `bark lines` to `avoid`). But do not make everything "smooth" and "rounded": that turns monsters into toys. Give bosses and scary ones "sharp", "angular", "hard-edged", "long and powerful, not fat", "terrifying", and put `fat, chubby, cute, round eyes` in `avoid`. This turned a toad-like dragon into a dragon king in one try.
- **Name real things.** "Ram horns curled round the cheeks", "crocodile head with a heavy brow ridge", "shaggy mantle of hanging moss" get designed; "big horns", "wedge head", "tufts" get traced from the grey base and look like a toy.
- Exact counts ("two tails", "three heads") only work when the base has them.

### 3. Generate
Use any image generator that accepts a reference picture. Give it the one guide file as reference, a wide `21:9` picture (or the widest it has), and the cheapest quality first. It was tested with Arcane Studio (`generate`, `tier` = `draft`); other generators may need small prompt changes. No image tool connected? Give the user the filled-in prompt and the guide file to use in their own generator, and ask for the result back. Use only the guide as reference: a finished creature added as a "style anchor" leaks its spots and grime. **Never send game or mod textures as references**; they are other people's art.

Fill the `[...]` parts and keep the rest word for word:

```
Create a finished RimWorld game creature sprite sheet: the same creature three times in a row on one flat colour.

VIEWS: the grey mannequin sheet in the reference picture is ONLY a guide for camera angle, pose, size, position and body proportions. Left = front view[VIEW]: it faces the viewer exactly, nose on the vertical centre line. Middle = exact side view facing right. Right = exact back view, no face. Do NOT copy the mannequin's plain toy-like outline or its seams: give the creature its own characterful, menacing silhouette. Every feature of the creature appears in all three views at the same place, size and colour. Leave the same empty margin around each view as in the reference; nothing touches the picture edge.

CREATURE: [DESCRIPTION]
THE SIDE VIEW MUST CLEARLY SHOW: [every outline feature, one by one, incl. mouth, ears, tail]
THE BACK VIEW MUST CLEARLY SHOW: [horns or ears at the top, what runs down the back, wings, tail at the bottom; held weapon on the right side]

STYLE: RimWorld creature sprite, clean flat vector game art. One thick, even, solid black outline around the whole silhouette; inner lines solid black, a little thinner and few. Build it from a few large bold shapes, readable at 64 pixels. Every colour area is a perfectly smooth, clean, plain matte fill with one slightly darker hard-edged shadow shape; the big body mass also fades softly darker toward its bottom. Light comes from straight above, equal on left and right. Muted, greyed, earthy, mid-dark, low-saturation colours. Eyes are small solid black [EYES], no iris, no shine. [FEET]Front and back views are perfectly left-right symmetrical.

BACKGROUND: flat pure magenta #FF00FF everywhere, no ground, no shadow under the creature, no text, no frames.
```

| Slot | beast, serpent | winged | insect | tall | brute, mass |
|---|---|---|---|---|---|
| `[VIEW]` | ` seen from high above, with the back stacked above the low-set head` | same as beast, plus the WINGS lines below | ` seen from high above, with the abdomen stacked above the low-set head` | ` with the head at the top of a long neck above the chest` | empty |
| `[EYES]` | `angry slanted almonds` | same | `shapes` | `angry slanted almonds` | `shapes` |
| `[FEET]` | `The belly hangs low; feet are only small rounded bumps on the bottom edge of the body. ` | same | empty | same as beast | empty |

**Winged guide:** add these two lines under VIEWS, or the wings flip between views:
```
WINGS: one single half-open wing pose, seen from three sides, exactly as in the reference. The wings grow from the shoulders and sweep back toward the tail. Left view: wing tips point UP. Middle view: wing tips point LEFT. Right view: wing tips point DOWN.
TAIL: left view: the tail is only at the very top, behind the body, and the chin is the lowest point with nothing below it. Middle view: at the left. Right view: at the bottom.
```
When you check the sheet, wing tips must point toward the tail in all three views.

**Bird guides (bird and longbird):** add these two lines under VIEWS instead:
```
WINGS: one single folded wing pose, seen from three sides, exactly as in the reference. The wings lie closed against the body, like a resting duck, and point toward the tail. Left view: only the rounded front edge shows at each side and the wing tips point UP behind the shoulders. Middle view: wing tips point LEFT. Right view: wing tips point DOWN.
TAIL: left view: hidden behind the body. Middle view: at the left. Right view: at the bottom.
```
Add `spread wings, raised arms` to `avoid`.

For the other guides, `[VIEW]` and `[FEET]`:
- shell: ` seen from high above, with the domed shell behind and above the low-set head`; feet line as beast.
- coil: ` with the raised head and neck above the stacked coils`; no feet line.
- crawler: ` seen from high above, with the body rings stacked above the low-set head`; no feet line.
- bird: ` with the head at the top, the chest below it and a folded feathered wing at each side`; feet line: `Two very short feet. `
- longbird: ` with the small head at the top of a long thin neck above the body and a folded feathered wing at each side`; feet line: `Two very short feet. `
- floater: ` with the head at the top, arms at the sides and the lower body narrowing to a point`; feet line: `It has no legs or feet and hovers. `
- scorpion: ` seen from high above, with the curled tail rising behind the low-set head and a pincer at each side`; no feet line.
- pawn: ` with the big round head sitting directly on a plain limbless body`; feet line: `It has no arms, no hands, no legs and no feet: the body is one plain rounded shape that simply ends at the bottom. `. Add `arms, hands, legs, feet, boots, trousers` to `avoid`.
Remove `claws and toes` from `avoid` for floater and scorpion.

`avoid` (the negative prompt; without such a field, add it at the end as "Avoid: ..."):
```
plush toy, stitched seams, grain, speckles, blotches, noise, dirt, weathering, cracks, scratches, individual hair strands, muscle definition, photorealism, painterly texture, 3D render, glossy highlights, glow, long legs, standing pose, claws and toes, turned head, three-quarter view, ground shadow, drop shadow, text, labels, borders
```

### 4. Look at the sheet
Check by eye, because the script cannot: is every feature in all three views, the back view too? Does the front face straight at you? Is it cut off? Are the legs short? Does it look like this creature and not the mannequin?
- **One wrong detail:** use the generator's edit function on that sheet, one fix per edit: "Change only the middle side-view creature: [fix]. Keep everything else exactly the same: all three creatures, their positions, line weight, colours, flat shading and the flat background."
- **Turned, cut off or wrong body:** generate again. After two failures change the description or the guide, not just the dice.

**What to expect** (20 new creatures, one try each, 2026-12-27): camera and style right in 18, ready to use in 12; after one redraw or edit of the rest 19 were usable. Plan on one or two tries per creature.

### 5. Finish
```
uv run SKILL/scripts/creature_tool.py finish SHEET.png --name DefName --out DIR
```
It removes the background and any ground shadow, flattens grain, sets the outline, mirrors front and back, caps colour strength, keeps one scale for all views, writes `DefName_south/east/north.png`, checks them against the real creatures' ranges and makes `DefName_preview.jpg`.

| Option | When |
|---|---|
| `--outline 1.8` | very large creatures and bosses, so the line is not too fat in game (default 2.7) |
| `--mirror off` | lopsided on purpose: held weapon, one horn, Anomaly-type horror |
| `--size 512` | bosses (default 256) |
| `--flatten 0` | fine detail got lost |
| `--max-sat 1` | a bright colour is intended |

Always open the preview: the bottom row shows the creature near game size. Fix every FAIL line; each says how.

### 6. Hand over
Put the three files in `Textures/Things/Pawn/<Name>/`, and use `Graphic_Multi` with the path without `_south`. The game mirrors east for west. Ask the user before using a more expensive quality.

## Other commands
- `creature_tool.py check DIR` scores any existing creature textures.
- `read_game_art.py OUTDIR` unpacks the vanilla and DLC creatures of RimWorld 1.7 to look at. Local study only.
