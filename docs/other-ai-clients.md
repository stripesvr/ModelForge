# Using ModelForge from other AI clients

Nothing in ModelForge is specific to Claude. The bridge is a standard MCP server over stdio, the tool
descriptions say what each tool is for, and the `guide` tool returns the working method as plain text, so
the model does not need a skill file or a special prompt to work well.

Only Claude was used to build and test this. The routes below follow the published formats but were not
run against other clients; see BLOCKERS.md.

## Any MCP client

Install the bridge (`pip install ./bridge`), start Blender with the add-on enabled, and register a stdio
server whose command is `modelforge-bridge`. Most clients take a JSON entry shaped like this, in whatever
file that client uses for MCP servers:

```json
{
  "mcpServers": {
    "modelforge": { "command": "modelforge-bridge", "env": { "MODELFORGE_PORT": "9876" } }
  }
}
```

If the client asks for a command and arguments separately, the command is `modelforge-bridge` with no
arguments (or `python -m modelforge_bridge`). The server sends short instructions on connect that tell the
model to call `guide` first.

## Models with function calling but no MCP

[function_tools.json](function_tools.json) holds all 166 tools (everything but the escape hatch) as JSON-Schema function definitions, the
format function-calling chat APIs accept. Pass that list as the tools, and when the model asks for a call,
run it with the command line client and return the printed JSON as the tool result:

```
modelforge call texture_fill "{\"object\": \"Crate\", \"color\": [0.5, 0.3, 0.2]}"
modelforge call render_view @args.json
```

`modelforge list` prints every tool. Results that include pictures list their file paths under `images`;
send those files to the model as images if it can see them.

## Models with neither

A model that can only write text can still drive Blender through a small loop that parses one JSON object
per turn (`{"tool": ..., "args": ...}`) and runs `modelforge call`. Put [guide.md](guide.md) (at least the
`start` section and the section for the job) and the tool list in the prompt.

## What makes a weaker model do well

- Tell it to call `guide` with topic `start`, then the topic for the job. The guides give an order of
  work and the numbers that mean done.
- Tell it to look after every few changes (`render_view`) and to finish with `asset_check`.
- Models that cannot see images can still work from numbers: `validate_mesh`, `measure`,
  `silhouette_compare`, `color_compare`, `texture_inspect` and `asset_check` all return measurements and
  the next fix as text.
