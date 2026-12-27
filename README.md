# RimWorld creature art

A skill that teaches Claude to draw creatures in RimWorld's style: front, side and back view, ready for a mod.

![Twenty-one creatures made with the skill, each from the front, side and back](examples/showcase.png)

These were made with the cheapest image quality, one to three pictures each (about 2 to 7 cents per creature). [More examples](examples/more_examples.png) from while the skill was being built.

## How it works

![A grey guide, the drawn creature, and the finished game files](examples/how_it_works.png)

There are 18 guides: beast, tall grazer, winged, bird, long-necked bird, lizard, coiled snake, insect, scorpion, segmented crawler, shell, six legs, two tails, three heads, brute, blob, floater, and a legless colonist-style pawn.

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

Start a new chat and ask: "Draw a horned swamp wolf for my RimWorld mod."

## Without Claude
Open `SKILL.md`, copy the prompt, fill in the parts in [brackets], and give it to your image generator together with a picture from `guides/`. Then run:

    uv run scripts/creature_tool.py finish SHEET.png --name MyCreature --out my_folder

## Good to know
- Expect one or two tries per creature. Always look at the result yourself.
- The example creatures and guides are AI- and script-made; no game or mod art is included. `scripts/read_game_art.py` unpacks your own copy of RimWorld 1.7 to look at: do not share those pictures or feed them to an image generator.
- Fan-made, not connected to Ludeon Studios.
