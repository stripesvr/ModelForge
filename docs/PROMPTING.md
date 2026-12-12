# How to prompt

ModelForge gives the AI tools that measure its own work. Your request decides whether it uses them well. This
page shows what to put in a request, with ones you can copy.

## The short version

A good request has five things:

1. **What it is, exactly.** "An HK USP Compact", not "a gun". "A 1960s transistor radio", not "a radio".
2. **How big.** A real measurement, or "look up the real size".
3. **What it is for.** Game asset, 3D print, a still render. This sets how much detail and how many polygons.
4. **When to show you.** "Show me the block-out before adding detail."
5. **What to tell you at the end.** "List what you guessed."

Template:

> Using ModelForge, make **[exact thing]**, **[size]**, for **[purpose]**. Follow the guide. Show me a render
> after the block-out and again when finished. At the end, list anything you guessed and anything still wrong.

## Why "follow the guide" helps

ModelForge has a tool called `guide` that returns a step-by-step method for each kind of work, with the
numbers that mean "done". Claude calls it on its own. Weaker models sometimes skip it and improvise, so say
it. The topics are:

`start`, `modeling`, `reference`, `texturing`, `pbr`, `sculpting`, `lighting_rendering`, `animation`,
`rigging`, `physics`, `video`, `effects`, `anything_else`, `quality`.

You can read them yourself in [guide.md](guide.md).

## Requests you can copy

### A simple object

> Using ModelForge, make a wooden stool 45 cm tall with three legs, as a low-poly game prop under 2,000
> triangles. Follow the modeling guide and show me a studio render.

### From reference pictures

> Model this with ModelForge. front.png is the front, side.png is the right side. It is a Fender Stratocaster;
> look up the real dimensions and record them with subject_facts. Follow the reference guide. Show me the
> block-out and its silhouette score before any detail. Tell me which measurements were guesses.

What makes a picture usable:

- Straight-on views (front, side, top), not three-quarter photos.
- A plain background, with the object not touching the edge of the picture.
- More than one view if you can. One picture cannot show thickness or the far side.
- If the outline is found in the wrong place (glow, shadow, a caption), say so:
  "the object is between pixels 46,8 and 262,168".

### Fine surface detail

> Add diamond checkering to both sides of the grip and ribs on the front strap. Put them in the normal map
> with surface_pattern, not as geometry.

### Paint and materials

> Texture the crate: green painted steel, rust along the bottom edge, bare metal on worn corners, raised
> rivets. Use a PBR set and show me the maps and a lit render.

> Give the wall a brick material with pbr_generate and show me its maps.

### Match the colours of a picture

> Project front.png onto the model and compare colours until the score is 0.9 or more.

### Sculpting

> Sculpt a stylised frog about 12 cm long. Block it out with blob_blockout first, then sculpt. Keep it
> symmetric. Show me a clay render from two angles every few passes.

### A lighter mesh from a sculpt

> Retopologize the frog to about 3,000 faces and bake the detail to a normal map.

### Rig and animate

> Rig the character with a simple armature and make a 24-frame walk cycle. Show me a contact sheet of the
> motion.

### Physics

> Drop the crate from 2 m onto the floor with rigid-body physics and show six frames of the fall.

### Light and render

> Set up a three-point studio light and render a 1920x1080 picture from a three-quarter angle to
> Desktop/shot.png.

### Fix a model that already exists

> Look at the object called Chair. Run asset_check, tell me what is wrong, then fix it and run it again.

### Export

> Export everything as chair.glb for Unity, with textures, at real-world scale.

### Something there is no dedicated tool for

> Use blender_search to find how to add a lattice deformer, then do it with operator_call.

## Giving feedback

Say **where** and **what**, the way you would to a person:

- "The trigger guard is too angular. Make it a smooth curve."
- "The slide is too tall compared with the picture."
- "Undo that. Restore the last checkpoint."
- "Stop adding detail and go back to the proportions."

Ask to see it from the side you care about: "show me a three-quarter render from the back".

## What makes results worse

| Request | Problem | Better |
|---|---|---|
| "Make a car" | No type, size or purpose, so every choice is a guess | "A 1970s VW Beetle, 4.1 m long, low-poly game asset" |
| "Make it perfect" / "ultra detailed" | Nothing to measure | "Silhouette score 0.9 or more in both views" |
| A three-quarter photo as the only reference | Cannot be scored against a straight-on view | Front and side views |
| Ten jobs in one message | Mistakes early on are built on | Model first, then texture, then animate |
| "Just use Python" | Skips the checks | Leave `execute_python` off; the general tools reach everything |

## Asking the AI to be honest

These lines cost nothing and help:

- "Look at each render before you say it is done."
- "Tell me which numbers were measured and which were guessed."
- "If a tool fails twice, stop and tell me instead of working around it."
- "Finish with finalize_asset and show me its result."

## Using a weaker or non-Claude model

- Start with: "Call the guide tool with topic start before anything else."
- Give one stage per message (block-out, then sections, then detail).
- Ask it to quote the numbers from tool results back to you.

Setup for other clients is in [other-ai-clients.md](other-ai-clients.md).

## What to expect

- Hard-surface props, furniture, vehicles and simple characters come out usable, usually after one or two
  rounds of feedback.
- From one picture, the outline can match well (0.9 or more) while thickness and the unseen side are
  estimates.
- Curved outlines are built from short straight segments and can look angular up close.
- It is slower than a person at fine sculpting, and it is not a substitute for an artist on a hero asset.

Known limits are listed in [BLOCKERS.md](../BLOCKERS.md) and [QUALITY.md](../QUALITY.md).
