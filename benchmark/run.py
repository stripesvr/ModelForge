"""Benchmark runner.

  python benchmark/run.py build <set> [brief ...]    run the strong-model builds (benchmark/strong_builds.py) into runs/<set>/strong/
  python benchmark/run.py score <set> [who]          score every finished run under runs/<set>/ (who: strong, weak)
  python benchmark/run.py sheet <set> [who]          one picture per run: beauty shot and the four views side by side
  python benchmark/run.py collect <set> <loop>       merge stats and reviews into benchmark/scores.json under entry <loop>

A "set" is a folder name under benchmark/runs, for example baseline or loop-1.
"""
import importlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "bridge"))
import mf  # noqa: E402
from common import find_blender  # noqa: E402

BRIEFS = sorted(os.listdir(os.path.join(HERE, "briefs"))) if os.path.isdir(os.path.join(HERE, "briefs")) else []


class ToolError(Exception):
    pass


def build(setname, briefs):
    builds = importlib.import_module("strong_builds")
    for b in briefs or BRIEFS:
        run = os.path.join(HERE, "runs", setname, "strong", b)
        if os.path.isdir(run):
            import shutil
            shutil.rmtree(run)
        mf.start(run)
        c = mf.client(run)
        t0 = time.time()

        def call(tool, _c=c, _run=run, **args):
            t = time.time()
            resp = _c.call(tool, args)
            mf.log(_run, tool, resp, time.time() - t)
            if not resp.get("ok"):
                raise ToolError("%s: %s" % (tool, json.dumps(resp.get("error"))[:600]))
            return resp["result"]

        status = "ok"
        try:
            getattr(builds, "build_" + b[3:])(call, run, os.path.join(HERE, "briefs", b))
        except ToolError as e:
            status = "stopped: %s" % e
        finally:
            c.close()
        mf.finish(run)
        print("BUILD %s %s (%.0f s)" % (b, status, time.time() - t0), flush=True)


def runs_of(setname, who=None):
    base = os.path.join(HERE, "runs", setname)
    for w in sorted(os.listdir(base)):
        if w.startswith("_") or not os.path.isdir(os.path.join(base, w)) or (who and w != who):
            continue
        for b in sorted(os.listdir(os.path.join(base, w))):
            run = os.path.join(base, w, b)
            if os.path.isdir(run):
                yield w, b, run


def score(setname, who=None):
    for w, b, run in runs_of(setname, who):
        blend = os.path.join(run, "result.blend")
        if not os.path.isfile(blend):
            print("SCORE %s/%s: no result.blend" % (w, b))
            continue
        with open(os.path.join(run, "score.log"), "w") as log:
            subprocess.run([find_blender(), "-b", "--factory-startup", blend, "--python", os.path.join(HERE, "_score_blender.py"), "--", run, os.path.join(HERE, "briefs", b)],
                           stdout=log, stderr=subprocess.STDOUT, timeout=900)
        ok = os.path.isfile(os.path.join(run, "score", "stats.json"))
        print("SCORE %s/%s %s" % (w, b, "ok" if ok else "FAILED, see score.log"), flush=True)


def sheet(setname, who=None):
    """Join beauty + four views into runs/<set>/<who>/<brief>/sheet.png, using Blender's Python for PNG reading."""
    script = os.path.join(HERE, "_sheet_blender.py")
    args = [run for _, _, run in runs_of(setname, who)]
    subprocess.run([find_blender(), "-b", "--factory-startup", "--python", script, "--"] + args, stdout=subprocess.DEVNULL, timeout=900)
    print("sheets written for %d runs" % len(args))


def pack(setname):
    """Blind review packets: runs/<set>/_review/<n>/ holds only the brief, the picture sheet and the items to judge."""
    import random
    import shutil
    base = os.path.join(HERE, "runs", setname)
    rows = [(w, b, run) for w, b, run in runs_of(setname) if not w.startswith("_") and os.path.isfile(os.path.join(run, "score", "stats.json"))]
    random.Random(len(rows) * 7919 + len(setname)).shuffle(rows)
    out = os.path.join(base, "_review")
    if os.path.isdir(out):
        shutil.rmtree(out)
    mapping = {}
    for i, (w, b, run) in enumerate(rows):
        d = os.path.join(out, "%02d" % (i + 1))
        os.makedirs(d)
        shutil.copyfile(os.path.join(HERE, "briefs", b, "brief.md"), os.path.join(d, "brief.md"))
        if os.path.isfile(os.path.join(run, "sheet.png")):
            shutil.copyfile(os.path.join(run, "sheet.png"), os.path.join(d, "renders.png"))
        st = json.load(open(os.path.join(run, "score", "stats.json"), "r", encoding="utf-8"))
        items = [{"id": c["id"], "requirement": c["requirement"]} for c in st["checklist"] if c["verdict"] is None]
        json.dump(items, open(os.path.join(d, "items.json"), "w", encoding="utf-8"), indent=1)
        mapping["%02d" % (i + 1)] = [w, b]
    json.dump(mapping, open(os.path.join(base, "_review_map.json"), "w", encoding="utf-8"), indent=1)
    print("packed %d review packets in %s" % (len(rows), out))


def unpack(setname):
    import shutil
    base = os.path.join(HERE, "runs", setname)
    mapping = json.load(open(os.path.join(base, "_review_map.json"), "r", encoding="utf-8"))
    n = 0
    for k, (w, b) in mapping.items():
        src = os.path.join(base, "_review", k, "review.json")
        if os.path.isfile(src):
            shutil.copyfile(src, os.path.join(base, w, b, "review.json"))
            n += 1
    print("reviews found: %d of %d" % (n, len(mapping)))


def tool_errors(run):
    n = bad = 0
    kinds = {}
    p = os.path.join(run, "calls.jsonl")
    if os.path.isfile(p):
        with open(p, "r", encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                n += 1
                if not r["ok"]:
                    bad += 1
                    kinds[r.get("error") or "?"] = kinds.get(r.get("error") or "?", 0) + 1
    return {"calls": n, "errors": bad, "kinds": kinds}


def collect(setname, loop):
    path = os.path.join(HERE, "scores.json")
    data = json.load(open(path, "r", encoding="utf-8")) if os.path.isfile(path) else {"entries": []}
    data["entries"] = [e for e in data["entries"] if e["loop"] != loop]
    entry = {"loop": loop, "set": setname, "runs": []}
    for w, b, run in runs_of(setname):
        row = {"model": w, "brief": b, "completed": os.path.isfile(os.path.join(run, "result.blend")), "tools": tool_errors(run)}
        sp = os.path.join(run, "score", "stats.json")
        if os.path.isfile(sp):
            st = json.load(open(sp, "r", encoding="utf-8"))
            row["rubric"] = st["rubric"]
            row["rubric_score"] = st["rubric_score"]
            row["triangles"] = st["triangles"]
            row["dimensions"] = st["dimensions"]
            row["beauty_shot"] = st["beauty"]
            checklist = st["checklist"]
            rp = os.path.join(run, "review.json")
            if os.path.isfile(rp):
                rv = json.load(open(rp, "r", encoding="utf-8"))
                by_id = {x["id"]: x for x in rv.get("checklist", [])}
                for it in checklist:
                    if it["verdict"] is None and it["id"] in by_id:
                        it["verdict"] = by_id[it["id"]].get("verdict")
                        it["evidence"] = (it["evidence"] + " | " if it["evidence"] else "") + "reviewer: " + str(by_id[it["id"]].get("evidence", ""))
                row["blind"] = rv.get("grades")
                if row["blind"]:
                    row["blind_mean"] = round(sum(row["blind"].values()) / len(row["blind"]), 2)
                row["flaws"] = rv.get("flaws")
            v = [it["verdict"] for it in checklist]
            row["checklist"] = checklist
            row["fidelity"] = {"met": v.count("met"), "partly": v.count("partly"), "not_met": v.count("not met"), "unjudged": v.count(None), "items": len(v)}
            row["fidelity_score"] = round(100.0 * (v.count("met") + 0.5 * v.count("partly")) / max(1, len(v)), 1)
        entry["runs"].append(row)
    data["entries"].append(entry)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1)
    print("%-6s %-20s %7s %8s %6s %s" % ("model", "brief", "rubric", "fidelity", "blind", "tool errors"))
    for r in entry["runs"]:
        print("%-6s %-20s %7s %8s %6s %s/%s" % (r["model"], r["brief"], r.get("rubric_score", "-"), r.get("fidelity_score", "-"), r.get("blind_mean", "-"),
                                               r["tools"]["errors"], r["tools"]["calls"]))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "build":
        build(a[1], a[2:])
    elif a[0] == "score":
        score(a[1], a[2] if len(a) > 2 else None)
    elif a[0] == "sheet":
        sheet(a[1], a[2] if len(a) > 2 else None)
    elif a[0] == "pack":
        pack(a[1])
    elif a[0] == "collect":
        if "--pooled" not in a:          # pooled reviews (runs/_pool) are filed by benchmark/pool.py instead
            unpack(a[1])
        collect(a[1], a[2])
