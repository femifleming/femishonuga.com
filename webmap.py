#!/usr/bin/env python3
"""Run inside your site folder:  python3 webmap.py
Scans every .html page, writes webmap.html, serves it and opens your browser.
Options: --no-serve (just write the file), --skip folder1,folder2"""
import argparse, sys, time, urllib.request, shutil, tempfile, functools, http.server, json, math, os, posixpath, re, subprocess, webbrowser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote, urljoin


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.heads, self.text, self.links, self.imgs = "", [], [], [], []
        self.media, self.levels = 0, []
        self.tag, self.skip, self.a = None, 0, None

    def handle_starttag(self, t, attrs):
        a = dict(attrs)
        if t in ("script", "style"): self.skip += 1
        if t in ("title", "h1", "h2", "h3"):
            self.tag = t
            if t != "title": self.heads.append(""); self.levels.append(int(t[1]))
        if t == "a" and a.get("href"):
            self.a = [a["href"], ""]; self.links.append(self.a)
        if t == "iframe" and a.get("src"): self.links.append([a["src"], "embeds"])
        if t in ("audio", "video"): self.media += 1
        if t == "img" and a.get("src"): self.imgs.append(a["src"])

    def handle_endtag(self, t):
        if t in ("script", "style"): self.skip -= 1
        if t == self.tag: self.tag = None
        if t == "a": self.a = None

    def handle_data(self, d):
        if self.skip: return
        if self.tag == "title": self.title += d; return
        if self.tag and self.heads: self.heads[-1] += d
        if self.a: self.a[1] += d
        if d.strip(): self.text.append(d.strip())


def resolve(src, href, domain):
    u = urlsplit(href.strip())
    if u.scheme not in ("", "http", "https"): return None, None
    if u.netloc and u.netloc.removeprefix("www.") != domain: return "ext", href
    if not u.path and not u.netloc: return None, None
    p = unquote(u.path)
    if u.netloc or p.startswith("/"): p = p.lstrip("/")
    else: p = posixpath.join(posixpath.dirname(src), p)
    p = posixpath.normpath(p or ".")
    if os.path.isdir(p): p = posixpath.normpath(posixpath.join(p, "index.html"))
    return "int", p


CSS_MISSING = []


@functools.lru_cache(maxsize=None)
def listing(folder):
    try: return set(os.listdir(folder or "."))
    except OSError: return set()


def exists(path):
    parts = path.split("/")
    return os.path.isfile(path) and all(x in listing("/".join(parts[:i])) for i, x in enumerate(parts))


def check_css(skip, domain):
    for root, dirs, names in os.walk("."):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in skip and d != "node_modules"]
        for name in names:
            if not name.endswith(".css"): continue
            f = posixpath.normpath(posixpath.join(root.replace(os.sep, "/"), name))
            with open(f, encoding="utf-8", errors="replace") as fh: css = fh.read()
            for ref in re.findall(r"""url\(\s*['"]?([^'")]+)""", css):
                kind, target = resolve(f, ref, domain)
                if kind == "int" and not exists(target): CSS_MISSING.append([f, target])


def progress(label, items, work):
    """Run work(item) on 6 threads, drawing a bar with elapsed time. Waits as long as it takes."""
    start, live = time.time(), sys.stdout.isatty()
    pool = ThreadPoolExecutor(6)
    jobs = {pool.submit(work, item): item for item in items}
    left = set(jobs)
    try:
        while True:
            _, left = wait(left, timeout=0.5)
            done = len(jobs) - len(left)
            mins, secs = divmod(int(time.time() - start), 60)
            bar = "#" * (24 * done // max(1, len(jobs))) if jobs else "#" * 24
            waiting = ", ".join(jobs[j].split("//")[-1].strip("/").split("/")[-1] for j in jobs if j.running())
            line = f"{label} [{bar:-<24}] {done}/{len(jobs)} {mins}:{secs:02d} {waiting}"
            if live: print("\r" + line[:shutil.get_terminal_size().columns - 1] + "\033[K", end="", flush=True)
            if not left: break
    except KeyboardInterrupt:
        print("\nStopped."); os._exit(130)
    print() if live else print(line)
    pool.shutdown()
    return {item: job.result() for job, item in jobs.items()}


# ---- webring: every site listed in webring.html, visited to see who links to whom
class Ring(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sites, self.section, self.text, self.item, self.field = [], "Webring", "", None, None
        self.listing = False

    def handle_starttag(self, t, attrs):
        href = dict(attrs).get("href") or ""
        if t in ("ol", "ul"): self.listing = True
        if t == "li": self.item = None
        if t == "a" and self.listing and self.lasttag in ("li", "a") and href.startswith("http"):
            self.item = dict(url=href, name="", tag="", section=self.section); self.sites.append(self.item); self.field = "name"
        elif t == "p":
            self.text = ""; self.field = "tag" if dict(attrs).get("class") == "append" else "section"

    def handle_endtag(self, t):
        if t in ("ol", "ul"): self.listing, self.item = False, None
        if t == "p" and self.field == "section" and self.text.strip().endswith(":"): self.section = self.text.strip(" :\n\t")
        if t in ("a", "p"): self.field = None

    def handle_data(self, d):
        if self.field == "section": self.text += d
        elif self.field and self.item: self.item[self.field] += d.strip()


def visit(address):
    def get(u):
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (webmap)"})
        with urllib.request.urlopen(req, timeout=60) as res: return res.read(600_000).decode("utf-8", "replace")
    try: page = get(address)
    except Exception: return dict(up=False, title="", about="", links=[])
    links = [urljoin(address, h) for h in re.findall(r"""href=["']([^"'#]+)""", page)]
    host = urlsplit(address).netloc
    for extra in [u for u in links if urlsplit(u).netloc == host and re.search(r"webring|links|friends", u, re.I)][:3]:
        try: links += [urljoin(extra, h) for h in re.findall(r"""href=["']([^"'#]+)""", get(extra))]
        except Exception: pass
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    about = re.search(r"""<meta[^>]+name=["']description["'][^>]+content=["']([^"'>]*)""", page, re.I)
    return dict(up=True, title=unescape(" ".join(title[1].split()))[:100] if title else "",
                about=unescape(about[1])[:300] if about else "", links=links)


def webring(own):
    if not os.path.exists("webring.html"): return dict(sites=[], edges=[])
    parser = Ring()
    with open("webring.html", encoding="utf-8", errors="replace") as fh: parser.feed(fh.read())
    first = {}
    for s in parser.sites: first.setdefault(s["url"], s)
    sites = list(first.values())
    found = progress("Webring", [s["url"] for s in sites], visit)
    def key(u): return urlsplit(u).netloc.lower().removeprefix("www.") + (urlsplit(u).path if "/~" in u else "")
    edges = []
    for i, a in enumerate(sites):
        info = found[a["url"]]
        hosts = {urlsplit(u).netloc.lower().removeprefix("www.") for u in info.pop("links")}
        a.update(info, back=bool(hosts & {own.lower(), "redeel.org"}))
        edges += [[i, j] for j, b in enumerate(sites) if i != j and key(b["url"]).split("/")[0] in hosts
                  and key(b["url"]).split("/")[0] != key(a["url"]).split("/")[0]]
    return dict(sites=sites, edges=edges)


# ---- repo diagrams. The idea (file tree + README -> linked component diagram) follows
# GitDiagram (MIT, github.com/ahmedkhaleel2004/gitdiagram), but reads the code instead of asking an AI.
REPO = re.compile(r"github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
CODE = set("py js mjs ts tsx jsx c h cc cpp hpp rs go swift m java kt lua sh rb scd pd ino dsp v sv css html json yml yaml toml cmake ld s".split())
VENDOR = {"node_modules", "vendor", "third_party", "build", "dist", "target", "__pycache__"}


def read_repo(slug):
    where = os.path.join(tempfile.gettempdir(), "webmap-repos", slug.replace("/", "__"))
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    def git(*args):
        return subprocess.run(["git", "-c", "credential.helper=", *args],  # anonymous: public repos only
                               capture_output=True, text=True, env=env, check=True).stdout.strip()
    try:
        if os.path.isdir(where):
            try: git("-C", where, "pull", "-q", "--ff-only")
            except subprocess.SubprocessError: shutil.rmtree(where, ignore_errors=True)
        if not os.path.isdir(where): git("clone", "-q", "--depth", "1", f"https://github.com/{slug}", where)
        branch = git("-C", where, "rev-parse", "--abbrev-ref", "HEAD")
    except (OSError, subprocess.SubprocessError):
        shutil.rmtree(where, ignore_errors=True)
        print("\n  could not read repo (private or missing):", slug)
        return None
    files, readme, total = {}, "", 0
    for root, dirs, names in os.walk(where):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in VENDOR]
        for name in names:
            full = os.path.join(root, name)
            if os.path.islink(full): continue  # never follow links out of a repo
            rel = os.path.relpath(full, where).replace(os.sep, "/")
            total += 1
            ext = name.rsplit(".", 1)[-1].lower()
            if (ext in CODE or name in ("Makefile", "Dockerfile") or ext == "md") and os.path.getsize(full) < 300_000:
                with open(full, encoding="utf-8", errors="replace") as fh: text = fh.read()
                if rel.lower() == "readme.md": readme = " ".join(re.sub(r"!\[[^\]]*\]\([^)]*\)|\|[-| :]*|<[^>]+>|[#*`>\[\]]|\(http\S+\)", " ", text).split())[:700]
                if ext != "md": files[rel] = text
    by_name = {}
    for f in files:
        base = posixpath.basename(f)
        for key in (base, base.rsplit(".", 1)[0]): by_name.setdefault(key, []).append(f)
    links = set()
    for f, text in files.items():
        refs = re.findall(r"[\w-]+\.[A-Za-z]{1,5}\b", text)
        for line in re.findall(r"^\s*(?:from|import|#include|use|mod|source|require)\b.*|require\(.*?\)|from ['\"].*?['\"]", text, re.M):
            refs += re.findall(r"[\w-]+(?:\.h\b)?", line)
        for ref in set(refs):
            hits = [h for h in by_name.get(ref, []) if h != f]
            if hits: links.add((f, max(hits, key=lambda h: len(posixpath.commonprefix([h, f])))))
    def weight(f):
        entry = posixpath.basename(f).split(".")[0].lower() in ("main", "index", "app", "lib", "makefile", "setup", "cli")
        return 3 * sum(f in pair for pair in links) + min(files[f].count("\n") / 100, 8) + 6 * entry
    keep = sorted(files, key=weight, reverse=True)[:30]
    at = {f: i for i, f in enumerate(keep)}
    nodes = [dict(path=f, group=f.rsplit("/", 1)[0] if "/" in f else "root", lines=files[f].count("\n") + 1,
                  symbols=list(dict.fromkeys(re.findall(
                      r"^\s*(?:(?:export|pub|async|static)\s+)*(?:def|class|function|fn|func|struct|(?:void|int|float|bool)\s)\s*\*?([A-Za-z_]\w+)",
                      files[f], re.M) + (re.findall(r"^(?!(?:else|return|if|for|while|switch)\b)[A-Za-z_][\w:<>]*[ \t\*&]+(?:[\w]+[ \t\*&]+)*([A-Za-z_][\w:]*)[ \t]*\([^;{}()]*\)[ \t\n]*(?:const[ \t\n]*)?\{", files[f], re.M)
                      if f.rsplit(".", 1)[-1] in ("c", "h", "cc", "cpp", "hpp", "ino") else [])))[:8]) for f in keep]
    return dict(slug=slug, branch=branch, total=total, readme=readme, nodes=nodes,
                edges=[[at[a], at[b]] for a, b in links if a in at and b in at])


def add_repos(nodes, own):
    wanted = sorted({r for n in nodes for r in n["repos"] if r.split("/")[1].lower() != own.lower()})
    found = {k: v for k, v in progress("Repos  ", wanted, read_repo).items() if v}
    for n in nodes: n["repos"] = [r for r in n["repos"] if r in found]
    return found


def scan(skip):
    domain = open("CNAME").read().strip().removeprefix("www.") if os.path.exists("CNAME") else ""
    check_css(skip, domain)
    files = []
    for root, dirs, names in os.walk("."):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in skip and d != "node_modules"]
        files += [posixpath.normpath(posixpath.join(root.replace(os.sep, "/"), n))
                  for n in names if n.endswith((".html", ".htm")) and n != "webmap.html"]
    files.sort()
    index = {f: i for i, f in enumerate(files)}
    nodes, edges = [], {}
    for i, f in enumerate(files):
        p = Page()
        with open(f, encoding="utf-8", errors="replace") as fh: p.feed(fh.read())
        ext, broken = [], []
        for href, label in p.links:
            kind, t = resolve(f, href, domain)
            label = " ".join(label.split())[:40]
            if kind == "ext": ext.append(t)
            elif kind == "int" and t in index:
                if index[t] != i: edges.setdefault((i, index[t]), label)
            elif kind == "int" and t.endswith((".html", ".htm")): broken.append(t)
        img = next((t for k, t in (resolve(f, s, domain) for s in p.imgs) if k == "int" and os.path.isfile(t)), "")
        text = re.sub(r"\s+", " ", " ".join(p.text))
        missing = sorted({t for k, t in (resolve(f, x, domain) for x in p.imgs) if k == "int" and not exists(t)})
        repos = sorted({f"{m[1]}/{m[2].removesuffix('.git')}" for m in map(REPO.search, ext) if m})
        nodes.append(dict(repos=repos, missing=missing, path=f, title=" ".join(p.title.split()) or posixpath.basename(f),
            group=f.split("/")[0] if "/" in f else "root", text=text[:12000], words=len(text.split()),
            heads=[[l, " ".join(h.split())] for l, h in zip(p.levels, p.heads) if h.strip()][:40], media=p.media,
            pics=list(dict.fromkeys(t for k, t in (resolve(f, x, domain) for x in p.imgs) if k == "int" and os.path.isfile(t)))[:24], imgs=len(p.imgs), img=img,
            ext=sorted(set(ext))[:12], broken=sorted(set(broken)),
            size=os.path.getsize(f)))
    seen = Counter(n["title"] for n in nodes)
    for n in nodes:
        if seen[n["title"]] > 1: n["title"] = posixpath.splitext(n["path"])[0].removeprefix("wiki/")
    dates, day = {}, ""
    try:
        log = subprocess.run(["git", "-c", "core.quotepath=off", "log", "--relative", "--no-renames", "--format=@%cs", "--name-only"],
                             capture_output=True, text=True, errors="replace").stdout
    except OSError: log = ""
    for line in log.splitlines():
        if line.startswith("@"): day = line[1:]
        elif line: dates.setdefault(line, [day, day, 0]); dates[line][0] = day; dates[line][2] += 1
    hops = {index["index.html"]: 0} if "index.html" in index else {}
    queue = list(hops)
    for a in queue:
        for x, b in edges:
            if x == a and b not in hops: hops[b] = hops[a] + 1; queue.append(b)
    stop = set("this that with from have your about more they will been were what when which there their would into also some than then them just like only other over such very".split())
    for i, n in enumerate(nodes):
        n["born"], n["updated"], n["edits"] = dates.get(n["path"], ["", "", 0])
        n["hops"] = hops.get(i)
        n["top"] = Counter(w for w in re.findall(r"[a-z]{4,}", n["text"].lower()) if w not in stop).most_common(10)
    bags = [Counter(re.findall(r"[a-z]{4,}", n["text"].lower())) for n in nodes]
    norm = [math.sqrt(sum(v * v for v in b.values())) or 1 for b in bags]
    for i, n in enumerate(nodes):
        sim = sorted(((sum(v * bags[j][w] for w, v in bags[i].items()) / norm[i] / norm[j], j)
                      for j in range(len(nodes)) if j != i), reverse=True)[:4]
        n["peers"] = [[j, round(c, 2)] for c, j in sim if c > .1]
    return domain or os.path.basename(os.getcwd()), nodes, [[a, b, l] for (a, b), l in edges.items()]


TEMPLATE = r"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>Web map</title>
<style>
*{box-sizing:border-box;margin:0}
body{background:#000;color:#fff;font:13px 'Times New Roman',Times,serif;overflow:hidden;height:100vh}
canvas,#nodes{position:fixed;inset:0;touch-action:none}
header,footer{position:fixed;left:0;right:0;z-index:5;display:flex;gap:10px;align-items:center;padding:8px 12px;background:#000e;font-family:'Times New Roman',Times,serif;overflow-x:auto;white-space:nowrap}
header{top:0;border-bottom:1px solid #2c2c2c}footer{bottom:0;border-top:1px solid #2c2c2c}
input,button{font:inherit;color:inherit;background:#1c1c1c;border:1px solid #444;padding:4px 9px}
button{cursor:pointer}button.off{opacity:.3}:focus-visible{outline:2px solid #fff}
#level{margin-left:auto}
.n{position:absolute;left:0;top:0;cursor:pointer;border:1px solid var(--c);background:#181818f2;box-shadow:0 0 18px -8px var(--c)}
.n b{display:block;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dot{width:10px;height:10px;border-radius:50%;background:var(--c)}
.chip{width:150px;height:28px;padding:5px 8px;font-size:12px}
.card{width:270px;height:196px;padding:10px;overflow:hidden}
.card p{color:#bbb;height:54px;overflow:hidden;margin:6px 0}
small{font:11px 'Times New Roman',Times,serif;color:var(--c)}
.bar{height:3px;background:#303030;margin:3px 0 7px}.bar i{display:block;height:100%;background:var(--c)}
.sel{border-width:2px;box-shadow:0 0 32px -4px var(--c);z-index:2}.dim{opacity:.2}
#full{position:fixed;inset:48px 3vw 52px;z-index:4;background:#161616fa;border:1px solid var(--c);display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:20px;padding:20px}
#full[hidden]{display:none}#full>div{overflow:auto}h1{font-size:26px;margin:8px 0}h2{font-size:14px;margin:18px 0 6px;color:var(--c)}
#full a{color:inherit;text-decoration-style:dotted}#full .row{display:block;width:100%;text-align:left;margin-bottom:4px;border-left:3px solid var(--k)}
iframe{width:100%;height:100%;border:0;background:#fff}
@media(max-width:700px){#full{grid-template-columns:1fr;inset:48px 8px 52px}iframe{height:320px}}
.n{transform:translate(-50%,-50%);transition:width .25s,height .25s,opacity .25s,box-shadow .25s;animation:pop .28s ease-out}
.n:hover{box-shadow:0 0 34px -4px var(--c)}
.card{height:250px}.r{display:flex;gap:8px;align-items:center;font-size:11px;margin-top:5px}.r span{width:64px}.r .bar{flex:1;margin:0}
#full:not([hidden]){animation:pop .32s ease-out}
@keyframes pop{from{opacity:0;scale:.9}}
svg text{fill:#bbb;font:9px 'Times New Roman',Times,serif}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
.card,.rich,.dossier{padding:10px;overflow:hidden}.card{height:170px}.rich{width:300px;height:320px}.dossier{width:350px;height:520px}
h3{font-size:12px;margin:8px 0 2px;border-bottom:1px solid #444}.go{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:1px 0}.go[data-go]:hover{background:#fff;color:#000}
.rich>*,.dossier>*,section{animation:rise .35s ease-out both}.dossier>:nth-child(n+7){animation-delay:.1s}.dossier>:nth-child(n+14){animation-delay:.2s}
.bar i{transform-origin:left;animation:grow .6s ease-out both}
@keyframes rise{from{opacity:0;translate:0 8px}}@keyframes grow{from{scale:0 1}}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-top:14px}.tiles div{border:1px solid #444;padding:8px}.tiles strong{display:block;font-size:17px}
section img{width:84px;height:84px;object-fit:cover;margin:0 6px 6px 0}
#gauge{width:90px;height:4px;background:#303030;flex:none}#depth{display:block;height:100%;background:#fff;transition:width .3s}
@media(max-width:700px){.tiles{grid-template-columns:1fr 1fr}}
.n.row{width:420px;height:30px;padding:5px 8px;font-size:12px}
.chip .spark,.row .spark{position:absolute;right:6px;bottom:7px;display:flex;gap:1px;align-items:flex-end}.spark i{width:2px;background:var(--c)}
.chip b,.row b{padding-right:20px}.n em{float:right;border:1px solid #666;padding:0 4px;font:11px 'Times New Roman',serif}
.hero::after{content:"";position:absolute;inset:2px;pointer-events:none;--l:linear-gradient(#fff,#fff);background:var(--l) 0 0/10px 2px,var(--l) 0 0/2px 10px,var(--l) 100% 0/10px 2px,var(--l) 100% 0/2px 10px,var(--l) 0 100%/10px 2px,var(--l) 0 100%/2px 10px,var(--l) 100% 100%/10px 2px,var(--l) 100% 100%/2px 10px;background-repeat:no-repeat}
@media(max-width:700px){.n.row{width:300px}}
#nodes{user-select:none;-webkit-user-select:none}
#toast{position:fixed;left:50%;translate:-50% 0;bottom:130px;z-index:6;background:#fff;color:#000;padding:10px 16px;border-radius:20px;font-size:15px;width:max-content;max-width:90vw;text-align:center;pointer-events:none;animation:toast 5s forwards}
@keyframes toast{0%{opacity:0;translate:-50% 12px}8%,85%{opacity:1}100%{opacity:0;visibility:hidden}}
.mobile header{flex-wrap:wrap;padding-top:calc(8px + env(safe-area-inset-top));white-space:nowrap}
.mobile #q{flex:1 1 100%;order:9;font-size:16px}.mobile #gauge{width:50px}
.mobile footer{flex-wrap:wrap;gap:6px;padding-bottom:calc(8px + env(safe-area-inset-bottom));overflow:visible}
.mobile #tools{display:flex;gap:6px;width:100%;overflow-x:auto;scrollbar-width:none}
.mobile #tools button{min-height:44px;min-width:44px;flex:none;border-radius:22px;font-size:15px;padding:4px 14px}
.mobile #tools button:active{scale:.92;background:#fff;color:#000}
.mobile #legend{display:contents}.mobile #status{width:100%;overflow:hidden;text-overflow:ellipsis;font-size:12px}
.mobile #full{display:block;overflow:auto;inset:calc(8px + env(safe-area-inset-top)) 8px calc(8px + env(safe-area-inset-bottom));z-index:7;padding:12px;overscroll-behavior:contain}
.mobile #full[hidden]{display:none}.mobile #full>div{overflow:visible}
.mobile #back{position:sticky;top:0;z-index:2;width:100%;min-height:44px;background:#fff;color:#000;font-size:16px}
.mobile iframe{height:60vh;margin-top:16px}
.mobile .tiles{grid-template-columns:1fr 1fr}
.mobile .n.row{width:var(--roww);height:var(--rowh)}
.mobile .n.card{width:var(--cardw);height:var(--cardh)}
.mobile .n.rich{width:var(--richw);height:var(--richh)}
.mobile .n.dossier{width:var(--dossierw);height:var(--dossierh)}
#brain{position:fixed;right:10px;bottom:56px;width:320px;z-index:8;background:#000;border:1px solid #fff;padding:8px;font-size:12px}
#brain canvas{position:static;display:block;width:100%;height:190px}#brain button{display:block;width:100%;text-align:left;margin-top:4px}
#brain.min>:not(#bhead){display:none}#brain.min{width:auto}#bhead{display:flex;gap:8px;justify-content:space-between;align-items:center}#bhead button{width:auto!important;margin:0!important}
@media(min-width:900px){.desktop.reading #full{right:345px}}
.mobile #brain{bottom:calc(130px + env(safe-area-inset-bottom))}.mobile #full #brain{position:static;width:100%;margin-top:10px}.mobile #brain button{min-height:40px}
#health,#time{position:fixed;left:10px;z-index:6;background:#000;border:1px solid #fff;padding:10px}
#health{top:56px;width:300px;max-height:60vh;overflow:auto}#health button{display:block;width:100%;text-align:left;margin-top:4px}#health h3{margin-top:10px}
#time{bottom:56px;right:345px;display:flex;gap:10px;align-items:center}#time input{flex:1;accent-color:#fff}#health[hidden],#time[hidden]{display:none}
.n.sick{outline:3px dashed #fff;outline-offset:3px}
.mobile #health{top:110px;right:10px;width:auto;max-height:45vh}.mobile #time{right:10px;bottom:calc(130px + env(safe-area-inset-bottom));flex-wrap:wrap}
#repo{position:fixed;inset:0;z-index:9;background:#000;animation:pop .35s ease-out}#repo[hidden]{display:none}
#repo>svg{width:100%;height:100%;touch-action:none;cursor:grab;user-select:none}
#rbar,#rinfo{position:absolute;left:10px;right:10px;background:#000;border:1px solid #444;padding:8px 10px}#rbar{top:calc(8px + env(safe-area-inset-top))}
#rinfo{bottom:calc(8px + env(safe-area-inset-bottom));max-height:30vh;overflow:auto}#repo a{color:#fff}#rbar button{margin-right:8px;min-height:34px}
#repo svg text{fill:#fff;font:13px 'Times New Roman',serif}#repo svg .sub{fill:#999;font-size:10px}#repo .deep{opacity:0;transition:opacity .3s}#repo .near .deep{opacity:1}#repo .near .far{opacity:0}
#repo .box{fill:#000;stroke:#fff}#repo .grp{fill:none;stroke:#555;stroke-dasharray:4 4}#repo .file{cursor:pointer}#repo .file:hover .box{stroke-width:3}
#repo path.wire{fill:none;stroke:#fff;opacity:.3;stroke-dasharray:6 5;animation:flow 1.2s linear infinite}#repo path.wire.on{opacity:1;stroke-width:2}@keyframes flow{to{stroke-dashoffset:-22}}
</style>
<canvas></canvas><div id="nodes"></div>
<header><strong id="site"></strong><span id="count"></span><input id="q" placeholder="Search pages ( / )" aria-label="Search pages"><span id="modes"><button data-m="stellar">Stellar (1)</button> <button data-m="orbit">Orbit (2)</button> <button data-m="matrix">Matrix (3)</button> <button data-m="spectra">Spectra (4)</button></span><button id="flight">Flight (F)</button><button id="sfx">Sound on</button><button id="wb">Webring (W)</button><button id="hb">Health (H)</button><button id="tb">Timeline (T)</button><span id="legend"></span><span id="level"></span><span id="gauge"><i id="depth"></i></span></header>
<div id="full" hidden></div>
<footer><button id="fit">Fit all (0)</button><span id="status">Scroll or pinch to zoom, drag to pan, click to pin, double-click to open.</span></footer>
<script>
const D=__DATA__,N=D.nodes,E=D.edges,$=s=>document.querySelector(s);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const url=p=>p.split('/').map(encodeURIComponent).join('/');
const groups=[...new Set(N.map(n=>n.group))],PAL=['#ffffff','#c4c4c4','#969696','#e2e2e2','#adadad','#808080','#d2d2d2','#bbbbbb'];
const color=g=>PAL[groups.indexOf(g)%PAL.length];
const off=new Set;let until='9999',health=false;const gone=n=>off.has(n.group)||(n.born||'9998')>until,bad=n=>n.broken.length||n.missing.length||(!n.in.length&&n.path!='index.html');let k=1,cx=0,cy=0,sel=null,hov=null,open=null,q='',goal=null;
N.forEach((n,i)=>{const g=groups.indexOf(n.group)/groups.length*6.283,r=40*Math.sqrt(i);
 n.x=Math.cos(g)*600+Math.cos(i*2.4)*r;n.y=Math.sin(g)*600+Math.sin(i*2.4)*r;n.in=[];n.out=[]});
E.forEach(([a,b,l])=>{N[a].out.push([b,l]);N[b].in.push([a,l])});
const maxDeg=Math.max(1,...N.map(n=>n.deg=n.in.length+n.out.length));
for(let t=0;t<350;t++){const heat=60*(1-t/350)+2;N.forEach(n=>{n.dx=-n.x*.02;n.dy=-n.y*.02});
 for(let i=0;i<N.length;i++)for(let j=i+1;j<N.length;j++){const a=N[i],b=N[j],x=a.x-b.x,y=a.y-b.y,d=x*x+y*y+1,f=38000/d;
  a.dx+=x*f/Math.sqrt(d);a.dy+=y*f/Math.sqrt(d);b.dx-=x*f/Math.sqrt(d);b.dy-=y*f/Math.sqrt(d)}
 E.forEach(([i,j])=>{const a=N[i],b=N[j],x=b.x-a.x,y=b.y-a.y,d=Math.hypot(x,y)+1,f=(d-260)*.04/Math.sqrt(1+Math.min(a.deg,b.deg));
  a.dx+=x/d*f;a.dy+=y/d*f;b.dx-=x/d*f;b.dy-=y/d*f});
 N.forEach(n=>{const d=Math.hypot(n.dx,n.dy)||1,m=Math.min(d,heat);n.x+=n.dx/d*m;n.y+=n.dy/d*m})}
groups.forEach(name=>N.filter(n=>n.group==name).forEach((n,i)=>n.code=name.slice(0,2).toUpperCase()+'-'+String(i+1).padStart(2,'0')));
const ranked=[...N].sort((a,b)=>b.deg-a.deg||b.words-a.words);ranked.forEach((n,i)=>n.rank=i+1);
const score=n=>(n.deg/maxDeg).toFixed(2),spark=n=>`<span class="spark">${metrics(n).map(([,v,m])=>`<i style="height:${2+9*Math.sqrt(v/m)}px"></i>`).join('')}</span>`;
const box=$('#nodes'),cv=$('canvas'),g=cv.getContext('2d');
N.forEach(n=>{n.el=document.createElement('div');n.el.tabIndex=0;n.el.style.setProperty('--c',color(n.group));n.el.style.borderStyle=['solid','dashed','dotted'][groups.indexOf(n.group)%3];box.append(n.el);
 n.el.onpointerenter=()=>hov=n;n.el.onpointerleave=()=>hov=null;
 n.el.onkeydown=e=>{if(e.key=='Enter')show(n)}});
const sx=n=>mode=='spectra'?innerWidth/2+(n.ox||0):(n.x-cx)*k+innerWidth/2,sy=n=>mode=='spectra'?n.py:(n.y-cy)*k+innerHeight/2;
const match=n=>!q||(n.title+n.path+n.text).toLowerCase().includes(q);
const bars=rows=>rows.map(([l,v,m])=>`<div class="r"><span>${esc(l)}</span><div class="bar"><i style="width:${v/m*100}%"></i></div>${v}</div>`).join('');
const go=(t,a)=>a.length?`<h3>${t}</h3>`+a.slice(0,4).map(([i,l])=>`<div class="go" data-go="${i}">${esc(N[i].title)} <small>${esc(l)}</small></div>`).join(''):'';
const words=(n,c)=>bars(n.top.slice(0,c).map(([w,v])=>[w,v,n.top[0][1]]));
function html(n,m){if(m=='dot')return'';if(m=='chip'||m=='row')return`<b><small>${n.code}</small> ${esc(n.title)}${m=='row'?` <small>Σ ${score(n)}</small>`:''}</b>${spark(n)}`;
 let h=`<em>Σ ${score(n)}</em><small>${n.code} · ${esc(n.path)}</small><b>${esc(n.title)}</b><p>${esc(n.text.slice(0,m=='card'?170:240))||'No text on this page.'}</p><small>${n.in.length} links in, ${n.out.length} out, ${n.words} words</small><div class="bar"><i style="width:${n.deg/maxDeg*100}%"></i></div>`;
 if(n.repos.length)h+=`<small>Repo diagram inside (${n.repos.length})</small><br>`;
 if(m=='card')return h+`<small>Keep zooming for more</small>`;
 h+=bars(metrics(n).slice(2))+`<h3>Frequent words</h3>`+words(n,m=='rich'?3:5);
 if(m=='rich')return h+`<small>${n.updated?'Updated '+n.updated:''}</small>`;
 return h+(n.heads.length?'<h3>Headings</h3>'+n.heads.slice(0,3).map(x=>`<div class="go">${esc(x[1])}</div>`).join(''):'')+go('Links to',n.out)+go('Linked from',n.in)+go('Related',n.peers.map(([i,c])=>[i,Math.round(c*100)+'%']))}
const maxOf=f=>Math.max(1,...N.map(f));
const MX=[maxOf(n=>n.in.length),maxOf(n=>n.out.length),maxOf(n=>n.words),maxOf(n=>n.imgs),maxOf(n=>n.ext.length)];
const metrics=n=>[['Links in',n.in.length],['Links out',n.out.length],['Words',n.words],['Images',n.imgs],['External',n.ext.length]].map((a,i)=>[...a,MX[i]]);
function radar(n){const m=metrics(n),P=(i,r)=>[130+Math.cos(i*1.2566-1.5708)*r,90+Math.sin(i*1.2566-1.5708)*r],poly=f=>m.map((a,i)=>P(i,f(a)).join()).join(' ');
 return`<svg viewBox="0 0 260 180" width="100%" style="max-width:340px" role="img" aria-label="Page profile">${[20,40,60].map(r=>`<polygon points="${poly(()=>r)}" fill="none" stroke="#444"/>`).join('')}<polygon points="${poly(([,v,x])=>6+54*Math.sqrt(v/x))}" fill="var(--c)" fill-opacity=".25" stroke="var(--c)"/>${m.map(([l,v],i)=>{const[x,y]=P(i,75);return`<text x="${x}" y="${y}" text-anchor="middle">${l} ${v}</text>`}).join('')}</svg>`}
// layouts
N.forEach(n=>{n.home=[n.x,n.y];n.tx=n.x;n.ty=n.y});
let mode='stellar';
function layout(m){mode=m;const v=N.filter(n=>!gone(n));N.forEach(n=>n.ox=0);
 if(m=='spectra')ranked.filter(n=>v.includes(n)).forEach((n,i)=>{n.tx=0;n.ty=i*40});
 if(m=='stellar')N.forEach(n=>[n.tx,n.ty]=n.home);
 if(m=='matrix'){let row=0;groups.forEach(name=>{const a=v.filter(n=>n.group==name);a.forEach((n,i)=>{n.tx=(i%12)*300;n.ty=row+Math.floor(i/12)*280});if(a.length)row+=Math.ceil(a.length/12)*280+160})}
 if(m=='orbit'&&v.length){const c=sel&&v.includes(sel)?sel:v.reduce((a,b)=>b.deg>a.deg?b:a),depth=new Map([[c,0]]),Q=[c];
  for(const n of Q)for(const[i]of n.out.concat(n.in))if(!depth.has(N[i])&&v.includes(N[i])){depth.set(N[i],depth.get(n)+1);Q.push(N[i])}
  const rings=[];v.forEach(n=>(rings[depth.get(n)??4]??=[]).push(n));let R=0;
  rings.forEach((a,d)=>{if(!a)return;if(d)R=Math.max(R+450,a.length*190/6.283);a.sort((p,q)=>groups.indexOf(p.group)-groups.indexOf(q.group)).forEach((n,i)=>{const t=i/a.length*6.283+d;n.tx=Math.cos(t)*R;n.ty=Math.sin(t)*R})})}
 document.querySelectorAll('#modes button').forEach(b=>b.style.background=b.dataset.m==m?'#555':'')}
// ratchet sound: one tooth per 5% of zoom
let ac,noise,sound=true,tooth=null,lastTick=0;
function unlock(){ac??=new AudioContext;if(ac.state=='suspended')ac.resume()}
['pointerdown','keydown','touchend','click'].forEach(t=>addEventListener(t,unlock,true));
function ratchet(t,v=k){const s=Math.floor(Math.log(v)/.05);if(tooth!==null&&s!=tooth&&sound&&ac?.state=='running'&&t-lastTick>22){lastTick=t;
 if(!noise){noise=ac.createBuffer(1,ac.sampleRate*.022,ac.sampleRate);const d=noise.getChannelData(0);d.forEach((_,i)=>d[i]=(Math.random()*2-1)*Math.exp(-i/(d.length*.12)))}
 const now=ac.currentTime,src=ac.createBufferSource(),bp=ac.createBiquadFilter(),vol=ac.createGain(),o=ac.createOscillator(),ov=ac.createGain();
 src.buffer=noise;src.playbackRate.value=.9+Math.random()*.2;bp.type='bandpass';bp.Q.value=4;bp.frequency.value=1500+500*Math.log(k+1)+(s&1)*350;vol.gain.value=.5;src.connect(bp).connect(vol).connect(ac.destination);src.start();
 o.type='triangle';o.frequency.setValueAtTime(190+(s&1)*40,now);ov.gain.setValueAtTime(.12,now);ov.gain.exponentialRampToValueAtTime(.001,now+.025);o.connect(ov).connect(ac.destination);o.start();o.stop(now+.03)}
 if(tooth!==null&&s!=tooth)buzz();tooth=s}
// flight: tour along real links
let flying=null;const seen=[];
function hop(){const next=(sel?sel.out.concat(sel.in).map(e=>N[e[0]]):N).filter(n=>!gone(n)&&!seen.includes(n));
 const n=next[Math.random()*next.length|0]||N[Math.random()*N.length|0];if(gone(n))return;sel=n;seen.push(n);if(seen.length>15)seen.shift();tz=null;goal={k:1.3,x:n.tx,y:n.ty};$('#status').textContent='Flying: '+n.path}
function flight(on){clearInterval(flying);flying=null;if(on){close();hop();flying=setInterval(hop,2600)}$('#flight').style.background=on?'#555':''}
let tz=null,ax=0,ay=0,vx=0,vy=0,prev=0;
const mobile=matchMedia('(pointer:coarse)').matches&&Math.min(screen.width,screen.height)<1100;
document.body.classList.add(mobile?'mobile':'desktop');
const buzz=()=>{if(mobile&&sound&&navigator.userActivation?.hasBeenActive)navigator.vibrate?.(8)};
const SIZE={dot:[10,10],chip:[170,28],row:[420,30],card:[270,170],rich:[300,320],dossier:[350,520]},ORDER=['dot','chip','card','rich','dossier'];
function fitSizes(){if(!mobile)return;const w=innerWidth,h=Math.max(200,innerHeight-250);
 SIZE.row=[Math.min(420,w-56),38];SIZE.card=[Math.min(270,w-40),170];SIZE.rich=[Math.min(300,w-40),Math.min(320,h)];SIZE.dossier=[Math.min(350,w-32),Math.min(520,h)];
 for(const[m,[x,y]]of Object.entries(SIZE))if(m!='dot'&&m!='chip')document.documentElement.style.setProperty('--'+m+'w',x+'px'),document.documentElement.style.setProperty('--'+m+'h',y+'px')}
function frame(t){
 const dt=Math.min(50,t-prev||16),ease=1-Math.exp(-dt/110);prev=t;
 N.forEach(n=>{n.x+=(n.tx-n.x)*ease*.6;n.y+=(n.ty-n.y)*ease*.6});
 if(tz){const nk=k+(tz-k)*ease,a=ax-innerWidth/2,b=ay-innerHeight/2;cx+=a/k-a/nk;cy+=b/k-b/nk;k=nk;if(Math.abs(tz-k)<.001)tz=null}
 if(!pts.size){cx-=vx/k;cy-=vy/k;const f=Math.exp(-dt/220);vx*=f;vy*=f}
 if(!repo)ratchet(t);if(mode=='spectra'){k=Math.max(.8,k);cx=0}
 if(goal){k+=(goal.k-k)*ease;cx+=(goal.x-cx)*ease;cy+=(goal.y-cy)*ease;if(Math.abs(goal.k-k)<.01&&Math.hypot(goal.x-cx,goal.y-cy)<1)goal=null}
 const d=Math.min(2,devicePixelRatio),W=innerWidth,H=innerHeight;if(cv.width!=W*d||cv.height!=H*d){cv.width=W*d;cv.height=H*d;cv.style.width=W+'px';cv.style.height=H+'px'}
 g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,W,H);
 g.fillStyle='#ffffff18';const s=60*k<20?120:60*k;for(let x=(W/2-cx*k)%s;x<W;x+=s)for(let y=(H/2-cy*k)%s;y<H;y+=s)g.fillRect(x,y,1.5,1.5);
 const spec=mode=='spectra',vis=N.filter(n=>!gone(n));let mid=null,extra=0;
 if(spec){N.forEach(n=>n.py=(n.y-cy)*k*(mobile?1.25:1)+H/2);mid=vis.reduce((a,b)=>!a||Math.abs(b.py-H/2)<Math.abs(a.py-H/2)?b:a,null);
  const st=k<.95?'row':k<1.45?'card':k<1.95?'rich':'dossier';extra=(SIZE[st][1]-SIZE.row[1])/2;
  if(mid){const at=mid.py;mid.form=st;vis.forEach(n=>{if(n!=mid){n.form='row';n.py+=Math.sign(n.py-at)*extra}})}}
 const f=(spec?hov||mid:hov||sel),near=new Set(f?[f,...f.in.concat(f.out).map(e=>N[e[0]])]:[]);
 E.forEach(([i,j,l],m)=>{const a=N[i],b=N[j];if(gone(a)||gone(b))return;const hot=a==f||b==f;
  const x=sx(a),y=sy(a),X=sx(b),Y=sy(b);g.beginPath();if(spec){const e=x+SIZE.row[0]/2+5,c=e+Math.min(W/2-230,30+Math.abs(Y-y)*.25);g.moveTo(e,y);g.bezierCurveTo(c,y,c,Y,X+SIZE.row[0]/2+5,Y)}else{g.moveTo(x,y);g.lineTo(X,Y)}
  g.strokeStyle=color(a.group)+(spec?(hot?'70':'08'):hot?'ff':f?'10':'38');g.lineWidth=hot?1.8:1;g.stroke();
  if(hot&&!spec){const p=matchMedia('(prefers-reduced-motion:reduce)').matches?.5:(t/1800+m*.13)%1;
   g.fillStyle='#fff';g.beginPath();g.arc(x+(X-x)*p,y+(Y-y)*p,2.5,0,7);g.fill();
   if(l&&k>.35&&f.deg<=14){g.font='11px Times New Roman,serif';const w=g.measureText(l).width+10,mx=(x+X)/2,my=(y+Y)/2;
    g.fillStyle='#000';g.fillRect(mx-w/2,my-9,w,18);g.strokeRect(mx-w/2,my-9,w,18);g.fillStyle=color(a.group);g.fillText(l,mx-w/2+5,my+4)}}});
 if(spec){g.font='11px Times New Roman,serif';vis.forEach(n=>{const x=Math.max(2,W/2-SIZE.row[0]/2-(mobile?24:90));g.fillStyle='#888';g.fillText(String(n.rank).padStart(2,'0'),x,n.py+4);if(!mobile)g.fillRect(x+22,n.py-1,4+50*n.deg/maxDeg,2)})}
 else groups.forEach(name=>{const a=vis.filter(n=>n.group==name);if(a.length<2)return;g.font='italic 14px Times New Roman,serif';g.fillStyle='#777';g.textAlign='center';
  g.fillText(name+' · '+a.length,a.reduce((t,n)=>t+sx(n),0)/a.length,Math.max(60,a.reduce((t,n)=>t+sy(n),0)/a.length-30));g.textAlign='left'});
 if(guess&&sel&&guess!=sel){g.save();g.setLineDash([9,7]);g.lineDashOffset=-t/40;g.strokeStyle='#fff';g.lineWidth=2.5;g.beginPath();g.moveTo(sx(sel),sy(sel));g.lineTo(sx(guess),sy(guess));g.stroke();g.restore()}
 const want=k<.35?'dot':k<.95?'chip':k<1.45?'card':k<1.95?'rich':'dossier',placed=[];
 const rank=n=>(n==f?1e6:0)+(near.has(n)?1e4:0)+(k<1.1?n.deg*50:0)-Math.hypot(sx(n)-W/2,sy(n)-H/2)/10;
 [...N].sort((a,b)=>rank(b)-rank(a)).forEach(n=>{const x=sx(n),y=sy(n);
  if(gone(n)||x<-200||x>W+200||y<-200||y>H+200){n.el.style.display='none';return}
  let m,r,st=spec?-1:ORDER.indexOf(want);if(spec){m=n.form;const[w,h]=SIZE[m==='row'?'row':m];r=[x-w/2,y-h/2,w,h]}if(!spec&&n==f&&k>.35)st=Math.max(st,2);
  for(;st>=0;st--){m=ORDER[st];const[w,h]=SIZE[m];r=[x-w/2,y-h/2,w,h];if(!st||n==f||!placed.some(p=>r[0]<p[0]+p[2]+4&&r[0]+w+4>p[0]&&r[1]<p[1]+p[3]+4&&r[1]+h+4>p[1]))break}
  if(m!='dot')placed.push(r);
  if(n.drawn!=m){n.drawn=m;n.el.innerHTML=html(n,m)}
  n.el.title=n.title;n.el.className=`n ${m}${n==sel?' sel':''}${n==f||n==mid?' hero':''}${health&&bad(n)?' sick':''}${!match(n)||(f&&!near.has(n))||(health&&!bad(n))?' dim':''}`;
  n.el.style.display='';n.el.style.zIndex=n==f?3:m=='dot'?0:1;n.el.style.translate=`${x}px ${y}px`});
 const c=f||vis.reduce((a,b)=>!a||Math.hypot(sx(b)-W/2,sy(b)-H/2)<Math.hypot(sx(a)-W/2,sy(a)-H/2)?b:a,null),
  msg=c?`${c.group} · ${c.code} ${c.title} · Σ ${score(c)} | ${flying?'flying':c==sel?'pinned':'in focus'} | ${placed.length||vis.length} of ${N.length} pages in view`:'No folders shown';
 if($('#status').textContent!=msg)$('#status').textContent=msg;
 $('#depth').style.width=(open?100:ORDER.indexOf(want)*18+8)+'%';
 $('#level').textContent=(open?'Full':{dot:'Overview',chip:'Titles',card:'Cards',rich:'Profile',dossier:'Dossier'}[want])+' '+Math.round(k*100)+'%';
 requestAnimationFrame(frame)}
function show(n){document.body.append(brain);const from=n.el.getBoundingClientRect();open=sel=n;tz=null;goal={k:2.8,x:n.tx,y:n.ty};const el=$('#full');el.hidden=false;el.style.setProperty('--c',color(n.group));
 const list=(t,a)=>a.length?`<section><h2>${t} (${a.length})</h2>`+a.map(([i,l])=>`<button class="row" data-i="${i}" style="--k:${color(N[i].group)}">${esc(N[i].title)} <small>${esc(l||N[i].path)}</small></button>`).join('')+'</section>':'';
 const sec=(t,b)=>b?`<section><h2>${t}</h2>${b}</section>`:'';
 const tiles=[['Words',n.words],['Minutes to read',Math.ceil(n.words/220)],['Links in',n.in.length],['Links out',n.out.length],['Images',n.imgs],['Audio or video',n.media],['Clicks from home',n.hops??'none'],['Commits',n.edits],['First commit',n.born||'none'],['Last commit',n.updated||'none'],['Size in KB',(n.size/1024).toFixed(1)],['Broken links',n.broken.length]];
 el.innerHTML=`<div><button id="back">Back to map${mobile?'':' (Esc)'}</button><h1>${esc(n.title)}</h1><small>${esc(n.path)}</small> <a href="${url(n.path)}" target="_blank">Open this page</a> <button id="share">Copy link</button>${n.repos.map(x=>` <button class="dive" data-r="${esc(x)}">Zoom into repo: ${esc(x.split('/')[1])}</button>`).join('')}
 <section class="tiles">${tiles.map(([l,v])=>`<div><strong>${v}</strong><small>${l}</small></div>`).join('')}</section>
 ${sec('Page profile',radar(n))}${sec('Frequent words',words(n,10))}
 ${sec('Outline',n.heads.map(([l,h])=>`<div style="padding-left:${(l-1)*14}px">${esc(h)}</div>`).join(''))}
 ${sec('Images',n.pics.map(x=>`<a href="${url(x)}" target="_blank"><img loading="lazy" src="${url(x)}" alt="${esc(x)}"></a>`).join(''))}
 ${list('Links to',n.out)}${list('Linked from',n.in)}${list('Related by wording',n.peers.map(([i,c])=>[i,Math.round(c*100)+'% similar']))}
 ${sec('External links',n.ext.map(u=>`<div><a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a></div>`).join(''))}
 ${sec('Broken links',n.broken.map(esc).join('<br>'))}${sec('Full text',`<p>${esc(n.text)}</p>`)}</div><iframe sandbox="allow-same-origin" title="Page preview" src="${url(n.path)}"></iframe>`;
 el.querySelectorAll('section').forEach((x,i)=>x.style.animationDelay=i*70+'ms');
 const to=el.getBoundingClientRect();if(from.width&&!matchMedia('(prefers-reduced-motion:reduce)').matches)el.animate([{clipPath:`inset(${Math.max(0,from.top-to.top)}px ${Math.max(0,to.right-from.right)}px ${Math.max(0,to.bottom-from.bottom)}px ${Math.max(0,from.left-to.left)}px)`},{clipPath:'inset(0px 0px 0px 0px)'}],{duration:450,easing:'cubic-bezier(.2,.8,.2,1)'});
 setHash('#'+url(n.path));
 el.querySelectorAll('.dive').forEach(b=>b.onclick=()=>openRepo(b.dataset.r));
 $('#share').onclick=e=>navigator.clipboard?.writeText(location.href).then(()=>e.target.textContent='Copied',()=>e.target.textContent=location.href);
 $('#back').onclick=close;if(mobile)$('#back').after(brain);learn(n);el.querySelectorAll('.row').forEach(b=>b.onclick=()=>show(N[b.dataset.i]))}
function close(){if(!open)return;closeRepo();document.body.append(brain);document.body.classList.remove('reading');open=null;$('#full').hidden=true;setHash('');goal={k:2,x:sel.tx,y:sel.ty}}
function zoom(f,x,y){if(open&&f>1&&open.repos.length){openRepo(open.repos[0]);return}if(open&&f<1){close();return}goal=null;vx=vy=0;ax=x;ay=y;tz=Math.min(3.2,Math.max(.05,(tz||k)*f));
 if(f>1&&tz>2.7){const n=N.filter(n=>!gone(n)).sort((p,q)=>Math.hypot(sx(p)-x,sy(p)-y)-Math.hypot(sx(q)-x,sy(q)-y))[0];if(n&&Math.hypot(sx(n)-x,sy(n)-y)<220)show(n)}}
function fit(){close();sel=null;const v=N.filter(n=>!gone(n));if(!v.length)return;
 if(mode=='spectra'){tz=null;goal={x:0,y:(innerHeight/2-90),k:1};return}tz=null;const X=v.map(n=>n.tx),Y=v.map(n=>n.ty),a=Math.min(...X),b=Math.max(...X),c=Math.min(...Y),d=Math.max(...Y);
 goal={x:(a+b)/2,y:(c+d)/2,k:Math.min(1.3,(innerWidth-80)/(b-a+100),(innerHeight-140)/(d-c+100))}}
[box,cv].forEach(el=>el.addEventListener('wheel',e=>{e.preventDefault();
 // Spectra: wheel over the list zooms, wheel beside it scrolls (pinch zooms anywhere)
 if(mode=='spectra'&&!open&&!e.ctrlKey&&Math.abs(e.clientX-innerWidth/2)>SIZE.row[0]/2){
  const step=e.deltaY*(e.deltaMode?16:1),last=(N.filter(n=>!gone(n)).length-1)*40;
  goal=tz=null;vx=vy=0;cy=Math.min(last,Math.max(0,cy+step/(k*(mobile?1.25:1))));return}
zoom(Math.exp(-e.deltaY*(e.ctrlKey?.01:.0015)),e.clientX,e.clientY)},{passive:false}));
const pts=new Map;let multi=false;let moved=0,down=null,last=[0,null];
addEventListener('pointerdown',e=>{if(e.target.closest('header,footer,#full,#brain,#health,#time,#repo'))return;pts.set(e.pointerId,e);if(pts.size==1)multi=false;else multi=true;moved=0;vx=vy=0;flight(false);down=N.find(n=>n.el.contains(e.target));goal=null});
addEventListener('pointermove',e=>{const p=pts.get(e.pointerId);if(!p)return;const dx=e.clientX-p.clientX,dy=e.clientY-p.clientY;moved+=Math.abs(dx)+Math.abs(dy);
 if(pts.size==2){const o=[...pts.values()].find(v=>v!=p),was=Math.hypot(p.clientX-o.clientX,p.clientY-o.clientY),is=Math.hypot(e.clientX-o.clientX,e.clientY-o.clientY);zoom(is/(was||1),(e.clientX+o.clientX)/2,(e.clientY+o.clientY)/2)}else if(down&&mode!='spectra'){down.tx=down.x+=dx/k;down.ty=down.y+=dy/k;if(mode=='stellar')down.home=[down.x,down.y]}
 else{if(down)down.ox=(down.ox||0)+dx;cx-=dx/k;cy-=dy/k;vx=dx;vy=dy}
 pts.set(e.pointerId,e)});
addEventListener('pointerup',e=>{if(!pts.delete(e.pointerId)||multi||moved>(mobile?14:6))return;const hit=e.target.closest?.('[data-go]');if(hit){down=N[hit.dataset.go];sel=down;tz=null;goal={k:2.2,x:down.tx,y:down.ty};return}sel=down||null;if(mode=='orbit'&&down){layout('orbit');goal={k:Math.max(k,.6),x:down.tx,y:down.ty}}
 if(down){buzz();if(last[1]==down&&e.timeStamp-last[0]<(mobile?8000:400))show(down);last=[e.timeStamp,down]}
 $('#status').textContent=sel?`Pinned: ${sel.path}, ${sel.deg} connections`:'Scroll or pinch to zoom, drag to pan, click to pin, double-click to open.'});
addEventListener('pointercancel',e=>pts.delete(e.pointerId));
addEventListener('keydown',e=>{if(e.key=='Escape'){close();$('#q').blur()}if(e.target.id=='q'||e.metaKey||e.ctrlKey)return;
 if('1234'.includes(e.key)){close();layout(['stellar','orbit','matrix','spectra'][e.key-1]);fit()}if(e.key=='f')flight(!flying);
 if(e.key=='/'){e.preventDefault();$('#q').focus()}if(e.key=='0')fit();if(e.key=='+'||e.key=='=')zoom(1.3,innerWidth/2,innerHeight/2);if(e.key=='-')zoom(.77,innerWidth/2,innerHeight/2)});
$('#q').oninput=e=>q=e.target.value.toLowerCase();
$('#q').onkeydown=e=>{if(e.key!='Enter'||!q)return;const n=N.find(n=>(n.title+n.path).toLowerCase().includes(q))||N.find(match);if(n){off.delete(n.group);sel=n;tz=null;goal={k:1.5,x:n.tx,y:n.ty}}};
groups.forEach(name=>{const b=document.createElement('button');b.textContent=name;b.style.borderColor=color(name);b.style.borderStyle=['solid','dashed','dotted'][groups.indexOf(name)%3];b.onclick=()=>{off.has(name)?off.delete(name):off.add(name);b.classList.toggle('off');layout(mode)};$('#legend').append(b,' ')});
document.querySelectorAll('#modes button').forEach(b=>b.onclick=()=>{close();layout(b.dataset.m);fit()});
$('#flight').onclick=()=>flight(!flying);$('#sfx').onclick=e=>{sound=!sound;e.target.textContent=sound?'Sound on':'Sound off'};
$('#full').addEventListener('wheel',e=>{if(e.ctrlKey){e.preventDefault();if(e.deltaY>0)close();else if(open&&open.repos.length)openRepo(open.repos[0])}},{passive:false});
addEventListener('wheel',()=>flight(false),{passive:true});
if(mobile){const t=document.createElement('div');t.id='tools';
 const mk=(label,fn)=>{const b=document.createElement('button');b.textContent=label;b.onclick=()=>{fn();buzz()};return b};
 t.append(mk('+',()=>zoom(1.45,innerWidth/2,innerHeight/2)),mk('−',()=>zoom(.69,innerWidth/2,innerHeight/2)),$('#fit'),mk('Surprise me',()=>{flight(false);hop()}),...document.querySelectorAll('#modes button'),$('#flight'),$('#sfx'),$('#wb'),$('#hb'),$('#tb'),$('#legend'));
 $('footer').prepend(t);document.querySelectorAll('#tools button').forEach(b=>b.textContent=b.textContent.replace(/ \(.\)$/,''));
 $('#q').placeholder='Search pages';
 const hint=document.createElement('div');hint.id='toast';hint.textContent='Swipe to browse, pinch to zoom, tap a page, tap it again to open';document.body.append(hint)}
fitSizes();addEventListener('resize',fitSizes);
layout(mobile?'spectra':'stellar');
$('#site').textContent=D.site;$('#count').textContent=N.length+' HTML pages';$('#fit').onclick=fit;fit();if(goal){({k,x:cx,y:cy}=goal);goal=null}requestAnimationFrame(frame);

// ---- next-page neural network: 8 inputs, 6 tanh units, 1 score per candidate page, softmax over all pages
const brain=document.createElement('div');brain.id='brain';if(mobile)brain.className='min';
brain.innerHTML='<div id="bhead"><strong>Next-page neural net</strong><button id="bmin">Show / hide</button></div><div id="bstat"></div><canvas width="640" height="380" role="img" aria-label="Neural network diagram and training loss"></canvas><div id="bguess"></div><button id="breset">Forget what you learned about me</button>';
document.body.append(brain);
const IN=['linked from here','links back here','shared words','same folder','popular page','you went there next','you visit it often','seen just now'],H=6,KEY='webmap-net-v1';
const fresh=()=>({a:Array.from({length:H},()=>IN.map(()=>Math.random()-.5)),b:Array(H).fill(0),o:Array.from({length:H},()=>Math.random()-.5),trans:{},visits:{},hist:[],steps:0,hits:0,tries:0,loss:[]});
let net=fresh();try{const v=JSON.parse(localStorage.getItem(KEY));if(v&&v.a)net=v}catch(e){}
const save=()=>{try{localStorage.setItem(KEY,JSON.stringify(net))}catch(e){}};
const feats=cur=>{const t=net.trans[cur.path]||{},total=Object.values(t).reduce((a,b)=>a+b,0)||1,most=Math.max(1,...Object.values(net.visits)),words=new Set(cur.top.map(w=>w[0]));
 return N.map(c=>{const ago=net.hist.lastIndexOf(c.path);return[+cur.out.some(e=>N[e[0]]==c),+c.out.some(e=>N[e[0]]==cur),c.top.filter(w=>words.has(w[0])).length/10,+(c.group==cur.group),c.in.length/MX[0],(t[c.path]||0)/total,(net.visits[c.path]||0)/most,ago<0?0:1/(net.hist.length-ago)]})};
function forward(X,skip){const h=X.map(x=>net.a.map((w,j)=>Math.tanh(w.reduce((s,v,i)=>s+v*x[i],net.b[j])))),z=h.map((v,c)=>c==skip?-1e9:v.reduce((s,q,j)=>s+q*net.o[j],0)),m=Math.max(...z),e=z.map(v=>Math.exp(v-m)),sum=e.reduce((a,b)=>a+b);return{h,p:e.map(v=>v/sum)}}
function train({X,y,skip},rate=.12){const{h,p}=forward(X,skip),ga=net.a.map(w=>w.map(()=>0)),gb=Array(H).fill(0),go_=Array(H).fill(0);
 p.forEach((pc,c)=>{const d=pc-(c==y);for(let j=0;j<H;j++){go_[j]+=d*h[c][j];const dh=d*net.o[j]*(1-h[c][j]**2);gb[j]+=dh;for(let i=0;i<8;i++)ga[j][i]+=dh*X[c][i]}});
 for(let j=0;j<H;j++){net.o[j]-=rate*go_[j];net.b[j]-=rate*gb[j];for(let i=0;i<8;i++)net.a[j][i]-=rate*ga[j][i]}return-Math.log(p[y]+1e-9)}
let guess=null,cur=null,todo=0,example=null,replay=[],probs=[],shown=Array(8).fill(0);
function predict(){if(!cur)return;const X=feats(cur),{p}=forward(X,N.indexOf(cur));probs=p.map((v,i)=>[v,i]).sort((a,b)=>b[0]-a[0]).slice(0,3);guess=N[probs[0][1]];shown=X[probs[0][1]];
 $('#bguess').innerHTML='Where you might go next:'+probs.map(([v,i])=>`<button data-n="${i}">${esc(N[i].title)} <small>${(v*100).toFixed(1)}%</small></button>`).join('');
 $('#bguess').querySelectorAll('button').forEach(b=>b.onclick=()=>show(N[b.dataset.n]))}
function learn(n){document.body.classList.add('reading');if(n==cur)return;
 if(cur){const X=feats(cur),y=N.indexOf(n),skip=N.indexOf(cur);example={X,y,skip};replay.push(example);if(replay.length>30)replay.shift();
  net.tries++;if(probs.some(q=>q[1]==y))net.hits++;const t=net.trans[cur.path]??={};t[n.path]=(t[n.path]||0)+1;todo=60}
 cur=n;net.visits[n.path]=(net.visits[n.path]||0)+1;net.hist=[...net.hist,n.path].slice(-8);save();predict()}
const bc=brain.querySelector('canvas'),b2=bc.getContext('2d');
function draw(t){if(todo>0){const l=train(example);if(todo%4==0&&replay.length>1)train(replay[Math.random()*replay.length|0],.05);net.steps++;net.loss=[...net.loss,l].slice(-160);if(--todo%10==0)predict();if(!todo)save()}
 $('#bstat').textContent=(todo?'Training now. ':'')+(net.tries?`${net.tries} moves learned, ${net.steps} steps, ${net.hits} of ${net.tries} moves were in its top 3`:'Untrained. Open two pages to give it a first lesson.');
 b2.clearRect(0,0,640,380);const I=i=>[220,20+i*38],M=j=>[400,42+j*48],O=[560,162];
 const wire=(a,b,w,i)=>{b2.setLineDash(w<0?[6,5]:[]);b2.strokeStyle=w<0?'#777':'#fff';b2.globalAlpha=Math.min(1,.15+Math.abs(w)/2);b2.lineWidth=Math.min(7,.5+Math.abs(w)*2);b2.beginPath();b2.moveTo(...a);b2.lineTo(...b);b2.stroke();
  if(todo){const q=(t/500+i*.07)%1,u=todo%20<10?q:1-q;b2.globalAlpha=1;b2.fillStyle='#fff';b2.fillRect(a[0]+(b[0]-a[0])*u-3,a[1]+(b[1]-a[1])*u-3,6,6)}};
 net.a.forEach((w,j)=>{w.forEach((v,i)=>wire(I(i),M(j),v,i+j*8));wire(M(j),O,net.o[j],j)});b2.setLineDash([]);b2.globalAlpha=1;
 const dot=([x,y],v)=>{b2.beginPath();b2.arc(x,y,11,0,7);const c=Math.round(30+225*Math.min(1,Math.abs(v)));b2.fillStyle=`rgb(${c},${c},${c})`;b2.fill();b2.strokeStyle='#fff';b2.lineWidth=2;b2.stroke()};
 b2.font='19px Times New Roman,serif';b2.textAlign='right';IN.forEach((l,i)=>{b2.fillStyle='#ccc';b2.fillText(l,202,26+i*38);dot(I(i),shown[i])});
 net.a.forEach((w,j)=>dot(M(j),Math.tanh(w.reduce((s,v,i)=>s+v*shown[i],net.b[j]))));dot(O,probs[0]?.[0]*4||0);b2.textAlign='left';
 b2.fillStyle='#ccc';b2.fillText('score',540,195);b2.fillText('error',470,300);const top_=Math.max(1,...net.loss);b2.strokeStyle='#fff';b2.beginPath();net.loss.forEach((l,i)=>b2.lineTo(470+i,370-l/top_*60));b2.stroke();
 requestAnimationFrame(draw)}
$('#bmin').onclick=()=>brain.classList.toggle('min');
$('#breset').onclick=()=>{net=fresh();replay=[];todo=0;cur=guess=null;probs=[];shown=Array(8).fill(0);net.loss=[];save();$('#bguess').textContent=''};
brain.addEventListener('pointerdown',e=>e.stopPropagation());
requestAnimationFrame(draw);

// ---- shareable links: webmap.html#wiki/textiles.html
function setHash(h){if(location.hash!==h)try{history.pushState(null,'',h||location.pathname+location.search)}catch(e){}}
function fromHash(){let want='';try{want=decodeURIComponent(location.hash.slice(1))}catch(e){}const n=N.find(n=>n.path==want);if(!n)return close();if(n!=open){off.delete(n.group);show(n)}}
addEventListener('popstate',fromHash);addEventListener('hashchange',fromHash);setTimeout(fromHash,150);
// ---- site health
const hp=document.createElement('div'),tl=document.createElement('div');hp.id='health';tl.id='time';hp.hidden=tl.hidden=true;document.body.append(hp,tl);
function toggleHealth(){health=!health;hp.hidden=!health;$('#hb').style.background=health?'#555':'';if(!health)return;close();
 const sec=(t,a,info)=>`<h3>${t} (${a.length})</h3>`+a.map(n=>`<button data-n="${N.indexOf(n)}">${esc(n.path)} <small>${esc(info(n))}</small></button>`).join('');
 hp.innerHTML='<strong>Site health</strong>'+sec('Broken page links',N.filter(n=>n.broken.length),n=>n.broken.join(', '))+sec('Missing images',N.filter(n=>n.missing.length),n=>n.missing.join(', '))+sec('Nothing links here',N.filter(n=>!n.in.length&&n.path!='index.html'),()=>'')+`<h3>Missing in stylesheets (${D.css.length})</h3>`+D.css.map(([f,t])=>`<div>${esc(f)}: ${esc(t)}</div>`).join('');
 hp.querySelectorAll('button').forEach(b=>b.onclick=()=>{const n=N[b.dataset.n];off.delete(n.group);sel=n;tz=null;goal={k:1.6,x:n.tx,y:n.ty}})}
// ---- timeline
const days=[...new Set(N.map(n=>n.born).filter(Boolean))].sort();let playing=null;
tl.innerHTML=`<button id="play">Play</button><button id="loop">Loop: on</button><input id="scrub" type="range" min="0" max="${Math.max(0,days.length-1)}" aria-label="Date"><span id="day"></span>`;
function setDay(i){const atEnd=i>=days.length-1;until=atEnd?'9999':days[i];$('#scrub').value=i;
 $('#day').textContent=days.length<2?'Needs more git history':`${days[i]}, ${N.filter(n=>(n.born||'9998')<=until).length} pages`;if(mode=='matrix'||mode=='spectra')layout(mode)}
let looping=true;$('#loop').onclick=e=>{looping=!looping;e.target.textContent='Loop: '+(looping?'on':'off')};
const stop=()=>{clearInterval(playing);playing=null;$('#play').textContent='Play'};
$('#scrub').oninput=e=>{stop();setDay(+e.target.value)};
$('#play').onclick=()=>{if(playing)return stop();let i=+$('#scrub').value;if(i>=days.length-1)i=0;setDay(i);$('#play').textContent='Pause';let hold=0;playing=setInterval(()=>{if(i<days.length-1){hold=0;return setDay(++i)}if(!looping)return stop();if(++hold>8)setDay(i=0)},180)};
function toggleTime(){tl.hidden=!tl.hidden;$('#tb').style.background=tl.hidden?'':'#555';stop();if(tl.hidden){until='9999';layout(mode)}else{close();fit();setDay(Math.max(0,days.length-1))}}
$('#wb').onclick=openRing;addEventListener('keydown',e=>{if(e.target.id!='q'&&!e.metaKey&&!e.ctrlKey&&e.key=='w')openRing()});
$('#hb').onclick=toggleHealth;$('#tb').onclick=toggleTime;
addEventListener('keydown',e=>{if(e.target.id=='q'||e.metaKey||e.ctrlKey)return;if(e.key=='h')toggleHealth();if(e.key=='t')toggleTime()});

// ---- deepest layer: a linked repo as a diagram
const rp=document.createElement('div');rp.id='repo';rp.hidden=true;document.body.append(rp);
let repo=null,view={x:0,y:0,z:1},fitZ=1,rmoved=0;const rpts=new Map;
function closeRepo(){repo=null;rp.hidden=true;rpts.clear()}
function place(){const g=rp.querySelector('#world');g.setAttribute('transform',`translate(${view.x} ${view.y}) scale(${view.z})`);g.classList.toggle('near',view.z>1.25)}
function rzoom(f,x,y){const z=view.z*f;if(z<fitZ*.6)return closeRepo();const nz=Math.min(4,z);view.x=x-(x-view.x)*nz/view.z;view.y=y-(y-view.y)*nz/view.z;view.z=nz;ratchet(performance.now(),nz);place()}
function openRepo(slug){const R=D.repos[slug];if(!R)return;repo=R;rp.hidden=false;
 const groups_={};R.nodes.forEach((n,i)=>(groups_[n.group]??=[]).push(i));const pos=[];let boxes='';
 // wrap big folders into a grid, then pack the folder boxes into rows shaped like the screen
 const G=Object.entries(groups_).map(([name,a])=>{const c=Math.ceil(Math.sqrt(a.length*Math.min(1,innerWidth/innerHeight)/2.5))||1;return{name,a,c,w:c*260-20,h:Math.ceil(a.length/c)*92+32}}).sort((p,q)=>q.h-p.h);
 const limit=Math.max(...G.map(q=>q.w),Math.sqrt(G.reduce((t,q)=>t+(q.w+60)*(q.h+50),0)*innerWidth/innerHeight*1.3));let x0=0,y0=0,row=0,w=0;
 G.forEach(q=>{if(x0&&x0+q.w>limit){x0=0;y0+=row+50;row=0}
  boxes+=`<rect class="grp" x="${x0}" y="${y0}" width="${q.w}" height="${q.h}"/><text class="sub" x="${x0+8}" y="${y0+18}">${esc(q.name)}</text>`;
  q.a.forEach((i,j)=>pos[i]=[x0+10+(j%q.c)*260,y0+28+Math.floor(j/q.c)*92]);w=Math.max(w,x0+q.w);row=Math.max(row,q.h);x0+=q.w+60});
 const h=y0+row;
 const wires=R.edges.map(([a,b])=>{const[x,y]=pos[a],[X,Y]=pos[b],right=X>x,x1=x+(right||X==x?220:0),x2=X+(right?0:220),bend=X==x?50:(x2-x1)/2;
  return`<path class="wire" data-a="${a}" data-b="${b}" d="M${x1} ${y+34}C${x1+bend} ${y+34} ${X==x?x2+bend:x2-bend} ${Y+34} ${x2} ${Y+34}"/>`}).join('');
 const files=R.nodes.map((n,i)=>{const[x,y]=pos[i],name=n.path.split('/').pop(),c=(a,b,dx,dy)=>`M${a} ${b+dy}v${-dy}h${dx}`;
  return`<g class="file" data-i="${i}" transform="translate(${x} ${y})"><rect class="box" width="220" height="68"/><path d="${c(3,3,9,9)}${c(217,3,-9,9)}${c(3,65,9,-9)}${c(217,65,-9,-9)}" fill="none" stroke="#fff" stroke-width="2"/>
  <text x="12" y="26">${esc(name.slice(0,30))}</text><text class="sub far" x="12" y="46">${n.lines} lines</text><g class="deep"><text class="sub" x="12" y="42">${n.lines} lines</text><text class="sub" x="12" y="58">${esc(n.symbols.join(', ').slice(0,44))}</text></g></g>`}).join('');
 const gh='https://github.com/'+slug;
 stage(boxes+wires+files,`<button id="rback">Back to page (Esc)</button><strong>${esc(slug)}</strong> <small>${R.total} files, ${R.nodes.length} shown, ${R.edges.length} connections</small> <a href="${gh}" target="_blank" rel="noopener">GitHub</a> · <a href="https://gitdiagram.com/${slug}" target="_blank" rel="noopener">AI version on GitDiagram</a>`,esc(R.readme)||'No README.',[0,0,w,h],i=>{const n=R.nodes[i];
  $('#rinfo').innerHTML=`<strong>${esc(n.path)}</strong> <small>${n.lines} lines</small> <a href="${gh}/blob/${url(R.branch)}/${url(n.path)}" target="_blank" rel="noopener">Read the code</a><div>${esc(n.symbols.join(', '))}</div>`})}
function stage(body,bar,info,[bx,by,w,h],pick){rp.hidden=false;rpts.clear();
 rp.innerHTML=`<svg role="img" aria-label="Diagram"><g id="world">${body}</g></svg><div id="rbar">${bar}</div><div id="rinfo">${info}</div>`;
 const top=innerWidth<700?110:70,room=innerHeight-top-innerHeight*.22;fitZ=Math.min(1.2,(innerWidth-30)/w,room/h);
 view={z:fitZ,x:(innerWidth-w*fitZ)/2-bx*fitZ,y:top+Math.max(0,(room-h*fitZ)/2)-by*fitZ};place();$('#rback').onclick=closeRepo;
 const svg=rp.querySelector('svg');svg.onwheel=e=>{e.preventDefault();rzoom(Math.exp(-e.deltaY*(e.ctrlKey?.01:.0015)),e.clientX,e.clientY)};
 svg.onpointerdown=e=>{rpts.set(e.pointerId,e);rmoved=0};
 svg.onpointermove=e=>{const p=rpts.get(e.pointerId);if(!p)return;const dx=e.clientX-p.clientX,dy=e.clientY-p.clientY;rmoved+=Math.abs(dx)+Math.abs(dy);rpts.set(e.pointerId,e);
  const o=[...rpts.entries()].find(q=>q[0]!=e.pointerId)?.[1];if(o)rzoom(Math.hypot(e.clientX-o.clientX,e.clientY-o.clientY)/(Math.hypot(p.clientX-o.clientX,p.clientY-o.clientY)||1),(e.clientX+o.clientX)/2,(e.clientY+o.clientY)/2);else{view.x+=dx;view.y+=dy;place()}};
 svg.onpointercancel=e=>rpts.delete(e.pointerId);
 svg.onpointerup=e=>{rpts.delete(e.pointerId);if(rmoved>10)return;const hit=document.elementFromPoint(e.clientX,e.clientY)?.closest('.file');if(!hit)return;const i=+hit.dataset.i;
  rp.querySelectorAll('.wire').forEach(q=>q.classList.toggle('on',+q.dataset.a==i||+q.dataset.b==i));pick(i)}}
// ---- webring: you at the top, members around the circle in listed order, extra lines where sites link each other
function openRing(){const S=D.ring.sites;if(!S.length)return;close();repo=D.ring;
 // an oval: you at the top, members clockwise in listed order, names outward so they stay readable
 const n=S.length,right=Math.ceil(n/2),left=n-right,rx=innerWidth<700?100:240,ry=Math.max(260,right*14+20),me=[0,-ry];
 const at=i=>{if(i<0)return me;const side=i<right?1:-1,j=side>0?i:n-1-i,c=side>0?right:left,y=-ry+(j+1)*2*ry/(c+1);return[side*rx*Math.sqrt(1-(y/ry)**2),y]};
 const curve=(a,b,cls)=>{const P=at(a),Q=at(b);return`<path class="${cls}" data-a="${a}" data-b="${b}" d="M${P}Q${(P[0]+Q[0])*.15} ${(P[1]+Q[1])*.15} ${Q}"/>`};
 let body=`<polygon points="${[me,...S.map((q,i)=>at(i))].join(' ')}" fill="none" stroke="#fff" stroke-width="1.5"/>`+D.ring.edges.map(([a,b])=>curve(a,b,'wire')).join('')+S.map((q,i)=>q.back?curve(i,-1,'wire'):'').join('');
 body+=S.map((q,i)=>{const[x,y]=at(i),side=x<0?-1:1,anchor=side<0?'end':'start',t=(cls,v)=>`<text class="${cls}" x="${side*12}" y="5" text-anchor="${anchor}">${esc(v.slice(0,34))}</text>`;
  return`<g class="file" data-i="${i}" transform="translate(${x} ${y})"><rect x="${side<0?-230:-8}" y="-13" width="238" height="26" fill="transparent"/><circle class="box" r="5"${q.up?'':' stroke-dasharray="2 2"'}/>${t('far',q.name||q.url)}<g class="deep">${t('',(q.name||q.url)+' · '+(q.tag||q.section))}</g></g>`}).join('');
 body+=`<circle cx="0" cy="${-ry}" r="9" fill="#fff"/><text x="0" y="${-ry-18}" text-anchor="middle">${esc(D.site)}, you are here</text>`;
 const back=S.filter(q=>q.back).length;
 stage(body,`<button id="rback">Back to map (Esc)</button><strong>Webring</strong> <small>${S.length} sites, ${back} link back, ${D.ring.edges.length} links between members</small>`,'Click a site for details, zoom for its category. A dashed dot did not answer when the map was built.',[-rx-240,-ry-40,2*rx+480,2*ry+60],i=>{if(i<0)return;const q=S[i];
  $('#rinfo').innerHTML=`<strong>${esc(q.name)}</strong> <small>${esc(q.section)} · ${esc(q.tag)}</small> <a href="${esc(q.url)}" target="_blank" rel="noopener">Visit ${esc(q.url)}</a><div>${esc(q.title)}</div><div>${esc(q.about)}</div><small>${!q.up?'Did not answer at build time':q.back?'Links back to you':'No link back found'}</small>`})}
addEventListener('keydown',e=>{if(repo&&e.key!='Tab'){e.stopImmediatePropagation();if(e.key=='Escape')closeRepo()}},true);
</script></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-serve", action="store_true")
    ap.add_argument("--skip", default="")
    ap.add_argument("--no-repos", action="store_true")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    site, nodes, edges = scan(set(args.skip.split(",")))
    if not nodes: raise SystemExit("No .html files here. cd into your site folder first.")
    repos = {} if args.no_repos else add_repos(nodes, site)
    if args.no_repos:
        for n in nodes: n["repos"] = []
    data = json.dumps(dict(ring=webring(site), repos=repos, site=site, nodes=nodes, edges=edges, css=CSS_MISSING)).replace("<", "\\u003c")
    with open("webmap.html", "w", encoding="utf-8") as fh: fh.write(TEMPLATE.replace("__DATA__", data))
    print(f"Wrote webmap.html: {len(nodes)} pages, {len(edges)} links")
    if args.no_serve: return
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=os.getcwd())
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as srv:
        link = f"http://127.0.0.1:{args.port}/webmap.html"
        print(f"Open {link}  (Ctrl+C to stop)")
        webbrowser.open(link)
        try: srv.serve_forever()
        except KeyboardInterrupt: pass


if __name__ == "__main__":
    main()
