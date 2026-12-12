# Loop 6: weak-model robustness and request fidelity

## Research
None from the web. The evidence was the baseline call logs of the weak model (Haiku): 10 failed calls over 7 briefs,
of kinds UNKNOWN_ARGUMENT, RENDER_FAILED and EXCEPTION, plus the tool complaints in each run's report.

## What changed
- Arguments: `object` and `objects` stand in for each other, `name` for `object`, any letter case, a table of common
  synonyms (`path` for `filepath`, `colour` for `color`, `name` for `label`), and "Did you mean" in the error.
- Every error has a hint that names the next call. Every result of a tool that changes the scene has `next`.
- New tool `requirements`: the request as a checklist stored in the scene; `check` measures sizes (whole model or
  one part), colour families, triangle limits, named parts, rig and animation; `mark` records what was judged by eye.
- New tool `finalize_asset`: applies transforms, cleans geometry, grounds and names the model, then reports
  `finished` only when no critical issue and no open requirement remains.
- `export_model` refuses with `NOT_FINISHED` while critical issues remain, unless `allow_issues=true`.
- Git-Bash style paths (`/c/...`) are understood on Windows.
- Guide topic `start` leads with the short path: requirements, build, `finalize_asset`, `studio_shot`.
- Tests: the `Forgiving` and `Finish` classes (11 tests).

## Result (weak model, same instructions before and after)
- Completed 7 of 7 briefs both times.
- Failed calls: baseline 10 of 484 calls, final 7 of 402 calls. Remaining kinds: UNKNOWN_ARGUMENT (5),
  MISSING_ARGUMENT (1), NOT_FOUND (1). All were recovered from in the next call. RENDER_FAILED and EXCEPTION are gone.
- All seven weak runs used `requirements` and `finalize_asset` without being told to by the benchmark prompt.
- Blind mean 4.17 to 4.45. Up on four briefs, flat on one, down slightly on two (vehicle 4.67 to 4.33, barrel 5.00
  to 4.83); those two differences are within what one reviewer varies by between sittings.

## What did not work
- "No tool misuse errors" was not reached: 7 failed calls remain. Synonyms added after the run cover two of them
  (`checkpoint name=`, `finalize_asset name=`). `validate_mesh` still takes one object, `measure` still needs `kind`,
  `camera_create` has no orbit-angle arguments.
- The weak model marks visual requirements "met" generously. `requirements` cannot check what only an eye can.
- Better tools did not make the weak model a better artist. Its shapes are still primitive (blind 3 to 6).


How this loop was measured: the six loops were researched one after another but implemented in two passes and measured together (run sets `loop-a` and `final`), because one benchmark round with blind review costs about as much as a loop's implementation. Per-loop score deltas therefore do not exist; the deltas below are for the whole pass. See DECISIONS.md.
