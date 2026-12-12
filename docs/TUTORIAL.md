# Tutorial: from nothing to your first model

This takes about 15 minutes. At the end, an AI will have built a model in your Blender while you watch.

You need:

- **Blender 4.2 or newer** ([blender.org](https://www.blender.org/download/)). Tested on 5.1.1, Windows 11.
- **Python 3.10 or newer** ([python.org](https://www.python.org/downloads/)). On Windows, tick "Add python.exe to PATH" in the installer.
- **An AI client that speaks MCP.** This tutorial uses Claude Code. Others are covered in [other-ai-clients.md](other-ai-clients.md).

There are two halves, and both must be running:

```
your AI client  <-->  modelforge-bridge (a small program)  <-->  the ModelForge add-on inside Blender
```

## Step 1. Get the files

Download this repository (green **Code** button > **Download ZIP**, then unzip), or:

```
git clone https://github.com/stripesvr/ModelForge.git
cd ModelForge
```

Every command below is run from inside that folder.

## Step 2. Install the bridge and build the add-on

Windows (PowerShell):

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install ./bridge
python scripts/build.py
```

macOS or Linux:

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install ./bridge
python scripts/build.py
```

When it finishes there is a file `dist/modelforge-0.4.0.zip`. That is the Blender add-on.

The same zip is on the [Releases page](https://github.com/stripesvr/ModelForge/releases/latest) if you only want the add-on file. You still need the
steps above for the bridge, which is what your AI client talks to.

## Step 3. Put the add-on in Blender

1. Open Blender.
2. **Edit > Preferences > Add-ons**.
3. Click the small arrow at the top right, then **Install from Disk**.
4. Pick `dist/modelforge-0.4.0.zip`.
5. Tick the box next to **ModelForge MCP**.

Now hover over the 3D view and press `N`. A sidebar opens. Click the **ModelForge** tab. It should say:

```
Listening on 127.0.0.1:9876
```

![The ModelForge sidebar tab](npanel.png)

If it says the address is in use, another program has that port. See [Changing the port](#changing-the-port).

## Step 4. Check the connection

In the terminal from step 2 (with the virtual environment still active):

```
modelforge ping
```

You should get `"ok": true`. Then make something:

```
modelforge call create_primitive "{\"type\": \"cube\", \"name\": \"Crate\", \"dimensions\": [1, 1, 0.5]}"
```

A box appears in Blender. If `ping` fails, go to [When it does not work](#when-it-does-not-work).

## Step 5. Connect your AI

### Claude Code

Find the full path of the bridge program. It is inside the virtual environment:

- Windows: `<this folder>\.venv\Scripts\modelforge-bridge.exe`
- macOS/Linux: `<this folder>/.venv/bin/modelforge-bridge`

Register it once, for every project:

```
claude mcp add modelforge --scope user -- "C:\path\to\ModelForge\.venv\Scripts\modelforge-bridge.exe"
```

Start a new Claude Code session and type `/mcp`. `modelforge` should be listed as connected.

To also give Claude the written method for working from reference pictures, copy the folder
`skills/reference-modeling` into `~/.claude/skills/`. This is optional: the `guide` tool returns the same
method on request.

### Claude Desktop

**Settings > Developer > Edit Config**, and add:

```json
{
  "mcpServers": {
    "modelforge": {
      "command": "C:\\path\\to\\ModelForge\\.venv\\Scripts\\modelforge-bridge.exe"
    }
  }
}
```

Restart Claude Desktop.

### Anything else

See [other-ai-clients.md](other-ai-clients.md). Only Claude has been tested.

## Step 6. Your first model

Keep Blender open and visible. In your AI client, type:

> Using ModelForge, make a coffee mug 9.5 cm tall with a handle. Follow the modeling guide, check the mesh,
> and show me a render when it is done.

What you should see, in order:

1. The AI calls `guide` and `requirements`. This is it reading the method and writing itself a checklist.
2. Shapes appear in Blender. Each call shows up in the ModelForge sidebar tab.
3. It checks its own work (`validate_mesh`, `render_view`) and fixes what it finds.
4. It ends with `finalize_asset` and `studio_shot`, and shows you the picture.

If you do not like a step, say so in plain words ("the handle is too thin"), or say **"restore the last
checkpoint"** to undo it. Every change the AI makes can be undone this way.

## Step 7. A model from a picture

This is the part that needs the most care, so here is what works.

1. **Pick a good picture.** Straight-on side, front or top view. Plain background. The whole object in
   frame, not touching the edge. Several views are much better than one.
2. **Tell the AI exactly what the object is**, and its real size if you know it. If you do not, ask the AI to
   look it up.
3. **Say which view each picture is.**

Example:

> Model this with ModelForge. side.png is the left side, muzzle to the left. It is an HK USP Compact; look up
> the real dimensions first. Follow the reference guide, show me the block-out before adding detail, and tell
> me which measurements you had to guess.

The AI then works in the order a 3D artist does:

| Stage | What it does | Tools |
|---|---|---|
| Facts | Records the real size and where it came from | `subject_facts` |
| Scale | Loads the picture, finds the object in it, sets the scale | `reference_load`, `reference_calibrate` |
| Block-out | One simple shape per real part | `create_profile_mesh`, `create_primitive` |
| Sections | Rounds, chamfers and tapers each part | `shape_section` |
| Check | Scores the outline against the picture (0 to 1) | `silhouette_compare` |
| Details | Cuts ports, slots and grooves. Locked until the score reaches 0.85 | `cut_details` |
| Fine texture | Checkering, ribs and stippling go in the normal map | `surface_pattern` |
| Finish | Cleans up, lights, renders | `finalize_asset`, `studio_shot` |

Here is that exact request, done with one side picture. The full script and result are in
[examples/pistol](../examples/pistol/).

![Pistol built from one side picture](images/pistol.png)

**Be realistic about one picture.** A side view shows length and height. It does not show thickness or the
other side, so those are looked up or guessed, and the AI should tell you which.

## Step 8. Colour and texture

> Paint it: matte black polymer frame, dark steel slide, and add wear on the edges. Show me the maps.

Or, for a tiling material:

> Give the floor a brick material with pbr_generate and render it.

More request ideas are in [PROMPTING.md](PROMPTING.md).

![Painted crate](images/crate.png)

## Step 9. Save and export

> Save the scene to Desktop/mug.blend and export a .glb for Unity.

Before any file is overwritten, the old one is copied to a `backups` folder next to it.

## Changing the port

If port 9876 is taken (for example by another Blender add-on):

1. In Blender: **Edit > Preferences > Add-ons > ModelForge MCP**, change the port (say 9877), then press
   **Stop Server** and **Start Server** in the sidebar tab.
2. Tell the bridge the same number. In Claude Code:

   ```
   claude mcp remove modelforge
   claude mcp add modelforge --scope user --env MODELFORGE_PORT=9877 -- "C:\path\to\ModelForge\.venv\Scripts\modelforge-bridge.exe"
   ```

   On the command line, set `MODELFORGE_PORT=9877` before `modelforge ping`.

## When it does not work

| What you see | Fix |
|---|---|
| `BLENDER_UNAVAILABLE` or "connection refused" | Blender is closed, or the server is stopped. Open the ModelForge tab and press **Start Server**. Check the port matches. |
| `UNAUTHORIZED` | The two halves have different tokens. Delete the file `~/.modelforge/token` and restart Blender. |
| The AI does not list any ModelForge tools | The bridge path is wrong. Run the `modelforge-bridge` program in a terminal: it should start and wait silently. Start a new AI session after fixing it. |
| No ModelForge tab in Blender | Press `N` in the 3D view. Check the add-on's box is ticked in Preferences. |
| A call never comes back | Blender is showing a dialog or is busy. Click on Blender and close the dialog. |
| After updating, Blender shows an error about `tools.json` | Restart Blender. It was still running the old version in memory. |

The longer list is in the [README](../README.md#troubleshooting).

## Updating

```
git pull
pip install ./bridge
python scripts/build.py
```

Then install the new zip in Blender the same way as in step 3, and restart Blender.

## Is it safe?

- Nothing leaves your computer. The add-on listens on `127.0.0.1` only and needs a secret token that is
  created on first run.
- The AI works through 135 fixed tools, not free-form code. A tool that can run Python exists
  (`execute_python`) but it is switched off unless you turn it on yourself, and every use is logged.
- Every change is checkpointed and can be undone with `restore`.

Details are in the [README](../README.md#safety).
