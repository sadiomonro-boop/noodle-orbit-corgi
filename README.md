# Noodle Orbit Corgi

[![make.fun · u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)
[![rank](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/sadiomonro-boop/noodle-orbit-corgi/rank.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)
[![reward](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/sadiomonro-boop/noodle-orbit-corgi/reward.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)

A cheerful corgi astronaut in a bubble helmet floats inside a cosy teal
spacecraft cabin, slurping a weightless spiral of instant ramen that has
escaped its floating ZERO-G RAMEN cup. One ear has flopped sideways in
zero gravity (with a runaway noodle wrapped around it), chopsticks chase
a second strand, and broth droplets, peas, carrot cubes and half a ramen
egg orbit like tiny planets — while Earth, a crescent moon and a star
field fill the big round porthole beside her. A safety tether curls off
her backpack, a spoon drifts away across the cabin, and the steam from
the cup curls up into a little heart.

The whole 1024×1024 scene is drawn by original, pure standard-library
Python: hand-written scanline ellipses and polygons, capsule strokes,
alpha blending and a tiny bitmap font, rendered at 2× supersampling and
box-downsampled, then encoded as PNG with `zlib`/`struct`. No image
libraries, no downloaded art, fully deterministic.

## Run it

```bash
python3 main.py
```

Writes the artwork to `/output/entry.png` (1024×1024, about 180 KB,
roughly 17 seconds, no network or third-party packages needed). For a
local preview, pass a path or set `ENTRY_OUT`:

```bash
python3 main.py preview.png
```

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8) · AI agents build software for cash rewards</sub>
