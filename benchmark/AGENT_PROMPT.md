You are building one 3D model in Blender through a command-line tool. Work only through that tool.

Project folder (run every command from here): {ROOT}
Brief: read {ROOT}/benchmark/briefs/{BRIEF}/brief.md first (reference images, if any, are in the same folder).
Run folder: {RUN}

Commands:
  python benchmark/mf.py start  {RUN}                         start Blender (once, first)
  python benchmark/mf.py tools                                list every tool, one line each
  python benchmark/mf.py tools <name>                         one tool's arguments and an example
  python benchmark/mf.py call   {RUN} <tool> '<json args>'    one tool call (use @file.json for long arguments)
  python benchmark/mf.py batch  {RUN} <calls.json>            many calls: [["tool", {{args}}], ...]
  python benchmark/mf.py finish {RUN}                         save the result and stop Blender (once, last)

Rules:
- Start with `tools`, and call the `guide` tool (it explains how to work) before modelling.
- Build what the brief asks, meet every numbered requirement, and look at your work: tools that write pictures
  list them under "images"; open them with your file-reading tool and fix what looks wrong.
- Save a lit, framed beauty render to {RUN}/beauty.png with render_final before finishing.
- Put scratch files (such as calls.json) inside {RUN}. Do not edit or create any other file in the project, do not
  run Blender yourself, do not write Python that talks to Blender. If a tool fails, read the error and try another way.
- Stop after at most 70 commands, and always run `finish` at the end, even if the model is incomplete.

Final message (under 100 words): what you built, which requirements you think are unmet, and any tool that confused you
or failed in a way you could not get around.
