# RimWorld creature art

A skill that teaches Claude to draw creatures in RimWorld's style: front, side and back view, ready for a mod.

![Twenty-one creatures built from scratch, each from the front, side and back](examples/builder_showcase.png)

Every body above was put together by the AI itself. They were painted with the cheapest image quality, one to three pictures each (about 2 to 7 cents per creature).

## The creature builder

![Grey bases built from shapes and parts, and the finished creatures](examples/builder_how.png)

The AI writes a small recipe: which shapes and ready-made parts, where they sit, how big they are. `scripts/creature_builder.py` turns it into a grey base that matches from all three sides, checks it, refuses bodies that look too much like an earlier one, and writes the painting prompt. There are 50 ready-made parts and 25 example recipes, and it can also shape its own parts. Arms and legs are off unless the creature needs them, like in the game. How to write a recipe: [BUILDER.md](BUILDER.md).

## Ordinary animals: ready-made guides

![Twenty-one creatures made with the pose guides](examples/showcase.png)


![A grey guide, the drawn creature, and the finished game files](examples/how_it_works.png)

[More examples](examples/more_examples.png). There are 18 guides: beast, tall grazer, winged, bird, long-necked bird, lizard, coiled snake, insect, scorpion, segmented crawler, shell, six legs, two tails, three heads, brute, blob, floater, and a legless colonist-style pawn.

## You need
- Claude Code (or another AI assistant that can read `SKILL.md` and run commands).
- An AI image generator that accepts a reference picture. It was tested with Arcane Studio only.
- [uv](https://docs.astral.sh/uv/), a free program that runs the finishing script. The first run downloads what it needs.

## Install
With git, inside your skills folder: `git clone https://github.com/Dratic95/rimworld-creature-art`

Or click **Code > Download ZIP**, unzip, rename the folder to `rimworld-creature-art`, and put it in your skills folder.

The skills folder is:
- Windows: `C:\Users\YOU\.claude\skills\`
- Mac and Linux: `~/.claude/skills/`

Start a new chat and ask: "Build a monster nobody has seen before for my RimWorld mod."

## Without Claude
Open `SKILL.md`, copy the prompt, fill in the parts in [brackets], and give it to your image generator together with a picture from `guides/`. Then run:

    uv run scripts/creature_tool.py finish SHEET.png --name MyCreature --out my_folder

## Good to know
- Expect one or two tries per creature. Always look at the result yourself.
- The example creatures and guides are AI- and script-made; no game or mod art is included. `scripts/read_game_art.py` unpacks your own copy of RimWorld 1.7 to look at: do not share those pictures or feed them to an image generator.
- Fan-made, not connected to Ludeon Studios.
