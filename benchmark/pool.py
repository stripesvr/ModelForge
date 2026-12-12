"""Blind review of two run sets together, so the reviewer cannot tell old from new.

  python benchmark/pool.py pack baseline final     shuffle every scored run of both sets into runs/_pool/NN/ (--strong: strong runs only)
  python benchmark/pool.py file                    copy each packet's review.json back into its run folder
                                                   (a set's earlier review is kept as review_first.json)
Then: python benchmark/run.py collect <set> <loop name> --pooled
"""
import json
import os
import random
import shutil
import sys

H = os.path.dirname(os.path.abspath(__file__))
POOL = os.path.join(H, "runs", "_pool")
MAP = os.path.join(H, "runs", "_pool_map.json")


WHO = ("strong", "weak", "mf", "plain")        # mf, plain: the head-to-head set (ModelForge tools against free Python)


def pack(sets):
    shutil.rmtree(POOL, ignore_errors=True)
    rows = []
    for st in sets:
        for w in WHO:
            for b in sorted(os.listdir(os.path.join(H, "briefs"))):
                run = os.path.join(H, "runs", st, w, b)
                if os.path.isfile(os.path.join(run, "score", "stats.json")):
                    rows.append((st, w, b, run))
    random.Random(20261211).shuffle(rows)
    m = {}
    for i, (st, w, b, run) in enumerate(rows):
        d = os.path.join(POOL, "%02d" % (i + 1))
        os.makedirs(d)
        shutil.copyfile(os.path.join(H, "briefs", b, "brief.md"), os.path.join(d, "brief.md"))
        shutil.copyfile(os.path.join(run, "sheet.png"), os.path.join(d, "renders.png"))
        s = json.load(open(os.path.join(run, "score", "stats.json"), encoding="utf-8"))
        items = [{"id": c["id"], "requirement": c["requirement"]} for c in s["checklist"] if c["verdict"] is None]
        json.dump(items, open(os.path.join(d, "items.json"), "w", encoding="utf-8"), indent=1)
        m["%02d" % (i + 1)] = [st, w, b]
    json.dump(m, open(MAP, "w"), indent=1)
    print(len(rows), "packets")


def file_reviews():
    m = json.load(open(MAP))
    for k, (st, w, b) in m.items():
        src = os.path.join(POOL, k, "review.json")
        run = os.path.join(H, "runs", st, w, b)
        if not os.path.isfile(src):
            print("no review for packet", k)
            continue
        dst = os.path.join(run, "review.json")
        first = os.path.join(run, "review_first.json")
        if os.path.isfile(dst) and not os.path.isfile(first):
            shutil.copyfile(dst, first)
        shutil.copyfile(src, dst)
    print("filed", len(m))


if __name__ == "__main__":
    if sys.argv[1] == "pack":
        if "--strong" in sys.argv:               # only the replayed strong builds (when no new weak runs were made)
            WHO = ("strong",)
        pack([a for a in sys.argv[2:] if not a.startswith("--")])
    else:
        file_reviews()
