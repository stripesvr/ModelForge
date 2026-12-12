You are building one 3D model in Blender through a command-line tool. Work only through that tool.

Project folder (run every command from here): {ROOT}
Brief: read {ROOT}/benchmark/briefs/{BRIEF}/brief.md first (reference images, if any, are in the same folder).
Run folder: {RUN}

Commands:
  python benchmark/plain.py start  {RUN}                  a new default Blender scene (once, first)
  python benchmark/plain.py exec   {RUN} <script.py>      run a Python script inside Blender (bpy is available); the scene is kept between calls
  python benchmark/plain.py look   {RUN} [view]           a screenshot of the scene: three_quarter (default), front, right, back, top
  python benchmark/plain.py info   {RUN}                  list the objects in the scene with sizes
  python benchmark/plain.py finish {RUN}                  save the result (once, last)

Rules:
- Write your Blender Python as script files inside {RUN} and run them with `exec`. Variables do not carry over between
  scripts; the scene does. Printed output and errors come back to you.
- Build what the brief asks, meet every numbered requirement, and look at your work: `look` writes a picture; open it
  with your file-reading tool and fix what looks wrong.
- Save a lit, framed beauty render to {RUN}/beauty.png from one of your scripts before finishing.
- Put scratch files inside {RUN}. Do not edit or create any other file in the project, do not run Blender yourself, and
  do not use anything under addon/, bridge/ or benchmark/mf.py. If a script fails, read the error and fix it.
- Stop after at most 70 commands, and always run `finish` at the end, even if the model is incomplete.

Final message (under 100 words): what you built, which requirements you think are unmet, and anything that failed in a
way you could not get around.
