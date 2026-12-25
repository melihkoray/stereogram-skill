---
name: stereogram
description: Make stereograms (Magic Eye, autostereograms, hidden 3D images) - a still picture or an animated, seamlessly looping video. Use whenever the user asks to make a stereogram, a Magic Eye picture, a hidden 3D image, an autostereogram, an animated stereogram or a stereogram video, to hide a shape or a 3D scene inside a pattern, or to turn a depth map into one. Parallel (wall-eyed) viewing, with a cross-eyed option. Not for anaglyph (red/cyan glasses) or side-by-side stereo photos.
---

# stereogram

Turns depth into a clean stereogram: a still (PNG + JPG) or a looping 60 fps video. Python 3 with
numpy and Pillow; ffmpeg for video; Blender only for your own 3D scenes. Nothing is downloaded.

`SKILL_DIR` below is the folder holding this file. Run commands from the user's working directory;
results go to `./stereogram-out/<name>/`. Never write into the skill folder.

## 1. Ask first, only what is missing

Take from the request what is already said. Ask the rest in **one** message:

| Question | Choices |
|---|---|
| What | a still picture, or a looping video |
| Subject (the hidden thing) | a built-in demo (`knot`, `ball`), their own depth map, or a 3D scene you build in Blender ("a whale", "a rocket"...) |
| Style | `gem`, `crystal`, `foil` |
| Colour | `synthwave`, `sunset`, `night`, `jewel`, or their own colours |

When style or colour is missing, show `SKILL_DIR/assets/styles.jpg` so they can pick. If they do not
care, use `gem` + `synthwave` and say so. Run `python3 SKILL_DIR/scripts/stereogram.py doctor` once
to see what is installed; without Blender only demos and depth maps are possible, so say that.

## 2. Make

```bash
S=SKILL_DIR/scripts/stereogram.py
python3 $S make --demo knot --style gem --color synthwave                 # still
python3 $S make --demo ball --video --style crystal --color night          # loop video
python3 $S make --depth depth.png --style foil --color sunset              # own depth map (white = near)
python3 $S make --depth frames_folder --video                              # own depth sequence
python3 $S make --scene suzanne --video --style gem --color jewel          # bundled Blender scene
python3 $S make --scene whale.py --video                                   # a scene you wrote
python3 $S make --depth depth.png --colors "#5B2EC0,#F43F8E,#FF9F1C"      # own colours, top to bottom
python3 $S check stereogram-out/<name>                                     # decode check again
python3 $S list                                                            # styles, colours, demos
```

| Option | Effect |
|---|---|
| `--cross` | for people who view cross-eyed (depth inverted). Default is parallel viewing |
| `--dots` | two fixation dots at the top, off by default |
| `--signature "yourname.com"` | a band with this text along the bottom, off by default |
| `--frame N`, `--loop N`, `--fps N`, `--repeat N` | which frame a still shows; frames per loop (150); frame rate (60); also write the loop N times in a row |
| `--depth-strength 0.8`, `--invert-depth` | flatter depth; for depth maps where black = near |
| `--shade X` | light on the subject, 0..1. Blender scenes use their light by default (lower it if the subject shows in the flat picture); demos and depth maps stay flat unless you ask |

A still takes seconds. A 150-frame video takes several minutes (run it in the background) and about
1.3 GB of RAM per worker (`--workers` to change).

## 3. Own subject: write a Blender scene

Copy `SKILL_DIR/scripts/blender/demo_scene.py` into the working directory and change `build(kit)`.
Read `references/scene-contract.md` first: it says what reads well in a stereogram (one big rounded
subject, few large background shapes) and how to make a seamless loop. Render one frame as a still,
look at `stereogram-out/<name>/passes/depth/d_0001.png` to check framing, then make the video.
Use built-in or procedural geometry. Do not download models without the user's permission.

## 4. Quality gate

`make` ends with a decode check: it recovers depth from the finished pixels and prints the share that
is correct. **Deliver only at 93% or more**, whole picture and subject. Below that, follow
`references/troubleshooting.md`, or tell the user the number and why. Do not lower the gate.

## 5. Deliver

- Say how to view it: **do not cross your eyes**. Get very close until the picture blurs, then back
  away slowly without trying to sharpen it (parallel / wall-eyed viewing). Crossing the eyes shows the depth inside out (hollow instead of
  solid); use `--cross` for people who prefer that. Details: `references/viewing-guide.md`.
- Send the PNG at full size; scaling it down or compressing it hard destroys the depth. Videos survive
  normal H.264 compression, heavy re-encoding by chat apps may not.
- **You cannot see stereo.** The numbers show that the depth is in the pixels, not that it looks good.
  Say this and let the user's eyes decide.

More: `references/how-it-works.md`, `references/new-style.md` (new textures and palettes).
