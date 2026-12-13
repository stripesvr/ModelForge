"""Blind realism review: shuffle chosen runs into runs/_rpool/NN/, then tabulate the reviewers' realism.json.

  python benchmark/realism.py pack <name> <set/who/brief> ...   e.g. v7/mf/01_radio v72/mf/09_fox
  python benchmark/realism.py prompts <name> <reviewers>         one prompt per reviewer. With one version per brief every
                                                                 reviewer sees every packet. With several versions of a
                                                                 brief (old and new) each reviewer sees each brief once,
                                                                 versions crossed over between reviewers, so nobody grades
                                                                 two versions of one model side by side (they anchor).
                                                                 Reviewer i writes realism_<i>.json
  python benchmark/realism.py table <name>                       print each run's grades (mean over reviewers) and copy
                                                                 the reviews back into the run as realism_<name>.json
Reviewers use REALISM_PROMPT.md unchanged. The map is runs/_rpool_map_<name>.json.
"""
import json
import os
import random
import shutil
import sys

H = os.path.dirname(os.path.abspath(__file__))
POOL = os.path.join(H, "runs", "_rpool")


def _map(name):
    return os.path.join(H, "runs", "_rpool_map_%s.json" % name)


def pack(name, runs):
    shutil.rmtree(POOL, ignore_errors=True)
    rows = list(runs)
    random.Random(name).shuffle(rows)
    m = {}
    for i, r in enumerate(rows):
        run = os.path.join(H, "runs", *r.split("/"))
        if not os.path.isfile(os.path.join(run, "sheet.png")):
            sys.exit("no sheet.png in " + r)
        d = os.path.join(POOL, "%02d" % (i + 1))
        os.makedirs(d)
        bdir = os.environ.get("REALISM_BRIEFS", "briefs")          # briefs_real for the realistic-brief sets
        shutil.copyfile(os.path.join(H, bdir, r.split("/")[-1], "brief.md"), os.path.join(d, "brief.md"))
        shutil.copyfile(os.path.join(run, "sheet.png"), os.path.join(d, "renders.png"))
        m["%02d" % (i + 1)] = r
    json.dump(m, open(_map(name), "w"), indent=1)
    print(len(rows), "packets")


def prompts(name, n):
    text = open(os.path.join(H, "REALISM_PROMPT.md"), encoding="utf-8").read().rstrip()
    m = json.load(open(_map(name)))
    keys = sorted(m)
    briefs = sorted({r.split("/")[-1] for r in m.values()})
    for i in range(n):
        ks = keys
        if len(briefs) < len(keys):
            ks = []
            for j, b in enumerate(briefs):
                versions = sorted(k for k in keys if m[k].split("/")[-1] == b)
                ks.append(versions[(i + j) % len(versions)])
            ks.sort()
        head = text.replace("`realism.json`", "`realism_%d.json`" % i) + "\n\nPacket folders:\n"
        p = os.path.join(POOL, "prompt_%d.txt" % i)
        open(p, "w", encoding="utf-8").write(head + "\n".join(os.path.join(POOL, k).replace("\\", "/") for k in ks) + "\n")
        print(p)


def table(name):
    m = json.load(open(_map(name)))
    rows = []
    for k, r in m.items():
        d = os.path.join(POOL, k)
        revs = [json.load(open(os.path.join(d, f), encoding="utf-8")) for f in sorted(os.listdir(d))
                if f.startswith("realism_") and f.endswith(".json")]
        if not revs:
            print("no review for", k, r)
            continue
        json.dump(revs, open(os.path.join(H, "runs", *r.split("/"), "realism_%s.json" % name), "w", encoding="utf-8"), indent=1)
        g = {key: sum(v["grades"][key] for v in revs) / len(revs) for key in revs[0]["grades"]}
        br = [v.get("breaks_realism", [""])[0] for v in revs]
        rows.append((r.split("/")[-1], r, g, sum(g.values()) / len(g), br))
    for b, r, g, mean, br in sorted(rows):
        print("%-28s %4.2f  %s  | %s" % (r, mean, " ".join("%s=%.1f" % kv for kv in g.items()), "; ".join(br)[:170]))
    print("mean photoreal %.2f, mean of all grades %.2f" % (sum(x[2]["photoreal"] for x in rows) / len(rows),
                                                          sum(x[3] for x in rows) / len(rows)))


if __name__ == "__main__":
    cmd, name = sys.argv[1], sys.argv[2]
    if cmd == "pack":
        pack(name, sys.argv[3:])
    elif cmd == "prompts":
        prompts(name, int(sys.argv[3]))
    else:
        table(name)
