# How it works

**The idea.** A pattern that repeats horizontally can be fused with the eyes pointed behind the screen:
each eye looks at a neighbouring repeat and the brain reads the distance between repeats as depth.
Far = repeats 228 px apart, near = 186 px apart (at 1920 px width).

**The solver**, for each row:

1. From the depth of every point, compute the two pixels (one per eye) that must have the same colour,
   separated by the distance that belongs to that depth.
2. **Hidden surfaces**: if something nearer blocks one eye's view of a point, no link is made for it.
3. Linked pixels form chains; a whole chain must be one colour. Chains are resolved **from the centre of
   the picture outwards**, so the errors that pile up along a chain are split between both sides.
4. All of this runs at 3x horizontal resolution (**sub-pixel separation**), so smooth surfaces stay
   smooth instead of breaking into depth steps.

**Colour.**

- The texture only supplies a rank from 0 to 1 for each chain.
- **Light** (from the Blender shade pass) is multiplied in per chain (the product along its links,
  limited to 0.35..1.35), so the subject gets volume without breaking the repeats. It also repeats
  across the row, so demos and depth maps are left flat unless `--shade` is given.
- The **palette** depends on the row: rank -> brightness -> times light -> colour. Brightness order is
  never broken, which keeps the matching unambiguous.

**Animation.** Every frame gets a **new texture** (seed from the frame's place in the loop). With one
fixed texture, the moving subject leaves ghost copies ("doors") at every repeat that are visible without
fusing the eyes. New noise every frame removes them; the loop still closes because the seeds repeat.

**Glare.** New texture each frame means flicker. It is proportional to how widely the brightness is
spread, so each style + colour pair has a tuned spread (target: mean change of 54 out of 255 per pixel).
Built-in pairs are tuned already; new ones are measured on four frames the first time and cached in
`stereogram-out/.tuning.json`.

**Decode check.** For every pixel the check finds the horizontal distance at which the picture best
repeats, and compares it with the distance the depth map asked for. Within 2 px counts as correct.
Borders are left out. Steep depth steps always lose a little (one eye cannot see behind an edge).
