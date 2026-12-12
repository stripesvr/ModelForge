"""Build the website's sub-pages (docs/*.html) from the Markdown docs, in the same look as docs/index.html.

  pip install markdown
  python scripts/build_site.py

Pictures are left out of the site pages and links to files that have no site page are turned into plain text.
"""
import os
import re

import markdown

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
PAGES = [  # source, output, title, nav label
    ("TUTORIAL.md", "tutorial.html", "Tutorial", "Tutorial"),
    ("PROMPTING.md", "prompting.html", "How to prompt", "Prompting"),
    ("tools.md", "tools.html", "Tool reference", "Tools"),
    ("guide.md", "guide.html", "The methods the AI follows", "Guide"),
    ("other-ai-clients.md", "clients.html", "Other AI clients", "Other AIs"),
]
LINKS = {src: out for src, out, _, _ in PAGES}
LINKS.update({"../README.md": "index.html", "README.md": "index.html"})


def slug(value, sep="-"):
    value = re.sub(r"[^\w\- ]", "", value.strip().lower())
    return value.replace(" ", sep)


def fix_link(m):
    text, href = m.group(1), m.group(2)
    if href.startswith(("http://", "https://", "#")):
        return m.group(0)
    path, _, frag = href.partition("#")
    if path in LINKS:
        target = LINKS[path]
        if frag and target != "index.html":
            target += "#" + frag
        elif frag in ("safety",):
            target += "#what"
        return "[%s](%s)" % (text, target)
    return text  # no page on the site for it: keep the words, drop the link


SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s · ModelForge</title>
<link rel="stylesheet" href="site.css">
</head>
<body>
<div class="bg"><div class="blob b1"></div><div class="blob b2"></div></div>
<nav><div class="wrap">
  <a class="logo" href="index.html"><i></i>ModelForge</a>
  <span>%(nav)s</span>
</div></nav>
<main class="wrap prose">
%(body)s
</main>
<footer><div class="wrap"><span>ModelForge · Free, GPL-3.0</span><span><a href="index.html">Home</a></span></div></footer>
</body>
</html>
"""


def main():
    for src, out, title, _ in PAGES:
        text = open(os.path.join(DOCS, src), encoding="utf-8").read()
        text = re.sub(r"^!\[[^\]]*\]\([^)]*\)\s*$\n?", "", text, flags=re.M)          # pictures on their own line
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)                               # pictures inside tables
        text = re.sub(r"^\|[ |]*\|\s*$\n\|[-| ]*\|\s*$\n(\|[ |]*\|\s*$\n)*", "", text, flags=re.M)  # tables left empty
        text = re.sub(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)\)", fix_link, text)
        md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"],
                               extension_configs={"toc": {"slugify": slug}})
        body = md.convert(text)
        body = body.replace("<table>", '<div class="tw"><table>').replace("</table>", "</table></div>")
        nav = "".join('<a href="%s"%s>%s</a>' % (o, ' class="on"' if o == out else "", label) for _, o, _, label in PAGES)
        with open(os.path.join(DOCS, out), "w", encoding="utf-8", newline="\n") as f:
            f.write(SHELL % {"title": title, "nav": nav, "body": body})
        print("wrote docs/" + out)


if __name__ == "__main__":
    main()
