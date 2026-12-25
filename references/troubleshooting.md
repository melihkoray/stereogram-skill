# Troubleshooting

| Symptom | Fix |
|---|---|
| Decode check below 93% on the subject | Steep depth steps, thin parts or a spiky outline: `--depth-strength 0.8` (or 0.7), blur the depth map slightly, make the subject bigger and rounder |
| Decode check low everywhere | Depth map noisy or very busy: smooth it. Own texture: see the rules in `new-style.md` |
| Nothing appears when viewing | Viewing cross-eyed or not far enough behind: see `viewing-guide.md`. Picture scaled so repeats exceed pupil distance |
| Shape looks inside out | Cross-eyed viewing (use `--cross`), or the depth map has black = near (`--invert-depth`) |
| Subject visible without fusing (repeated bands) | `--shade 0.5` or `--shade 0` (leave `--shade` out for demos and depth maps); prefer darker colours or a coarser style (`gem`) |
| Flicker is tiring | `foil` is the busiest style: try `gem` or `crystal`. A smaller `--spread` (e.g. 0.16) is calmer and paler |
| Animation feels jumpy | More frames per loop (`--loop 240`) with the same motion |
| Video looks mushy | `--crf 18`; do not downscale; watch it at full screen |
| "Blender was not found" | Install Blender or set `BLENDER=/path/to/blender`. Demos and depth maps need no Blender |
| "ffmpeg is needed" | Install ffmpeg, or make stills |
| Out of memory, or the computer crawls | `--workers 2` |
| Where do depth maps come from? | Any 3D tool's Z pass, a depth estimation model, or grey painting (white = near, soft edges) |
