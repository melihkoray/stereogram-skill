# stereogram - a Claude skill for Magic Eye pictures and loops

Ask Claude for a stereogram and get one: a still, or a **seamlessly looping animated stereogram**.
The focus is a clean image: centre-out solving, hidden-surface removal, sub-pixel depth, a fresh texture
on every frame (no ghost outlines), and a built-in check that decodes the depth back out of the result.

![A stereogram made by the skill: a knot hidden in a gem pattern](assets/knot.jpg)

Open the picture at full size, get very close until it blurs, then back away slowly without trying
to sharpen it. A knot stands out of the pattern.

Write-up with the viewing guide, how it works and an animated example:
[How to Make a Stereogram with Blender and Claude](https://melihkoray.com/blog/how-to-make-a-stereogram)

## Install

```bash
git clone https://github.com/melihkoray/stereogram-skill ~/.claude/skills/stereogram
```

Start a new Claude Code session. To update later: `git -C ~/.claude/skills/stereogram pull`.

Without git: download the repository as a ZIP and copy the folder to `~/.claude/skills/stereogram`,
so that `~/.claude/skills/stereogram/SKILL.md` exists.

## Requirements

- Python 3.9+ with `numpy` and `Pillow`
- `ffmpeg` for video
- Blender 4.2 or newer, only for custom 3D scenes (tested with 5.1)
- About 1.3 GB of RAM per parallel worker when making videos

Developed on macOS. Linux should work; Windows is untested.

## Three prompts to try

1. "Make me a stereogram of the knot demo, gem style, synthwave colours."
2. "Make a looping Magic Eye video of a whale turning slowly. Night colours, crystal style."
3. "Turn my depth.png into a stereogram with my brand colours #0F766E and #C2703D."

## Viewing

Do not cross your eyes: that turns the depth inside out and the shape looks like a pit. Get very close
until the picture blurs, then back away slowly without refocusing. More in
`references/viewing-guide.md`.

## Without Claude

`python3 scripts/stereogram.py make --demo knot` (see `--help`).

## Licence

MIT, (c) 2026 Melih Koray.
