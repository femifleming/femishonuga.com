#!/usr/bin/env python3
"""Collect open calls, grants, residencies and jobs into opportunities.json and .ics.
Edit SOURCES to add or remove places to look. Standard library only."""
import json, re, time, html, datetime as dt, urllib.request, urllib.robotparser
from urllib.parse import urljoin
UA = "femishonuga-opportunity-log/1.0 (+https://femishonuga.com)"
# (type, mode, address, link pattern)
SOURCES = [
    ("job",  "wp",   "https://itp.nyu.edu/opportunities/wp-json/wp/v2/posts?per_page=40", None),
    ("job",  "page", "https://roulette.org/opportunities/", None),
    ("call", "rss",  "https://contemporaryperformance.com/feed/", None),
    ("call", "list", "https://opencallradar.com/open-calls/discipline/sound-music", r"/open-calls/(?!discipline|country|fee|funding|deadline|curated|eligibility)[a-z0-9-]{12,}$"),
    ("call", "list", "https://opencallradar.com/open-calls/discipline/digital-new-media", r"/open-calls/(?!discipline|country|fee|funding|deadline|curated|eligibility)[a-z0-9-]{12,}$"),
    ("call", "list", "https://www.xhbt.org/open-calls", r"/open-calls/[a-z0-9-]{8,}$"),
]
WORDS = r"sound|audio|music|sonic|electronic|installation|media art|new media|technolog|acoustic|spatial|radio|architect|a/v\b|creative cod"
MON = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DATE = r"((?:[A-Z][a-z]{2,8}\.? \d{1,2},? 20\d\d)|(?:\d{1,2} [A-Z][a-z]{2,8} 20\d\d)|20\d\d-\d\d-\d\d)"
_robots = {}

def fetch(url):
    root = "/".join(url.split("/")[:3])
    if root not in _robots:
        r = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(root + "/robots.txt", headers={"User-Agent": UA})
            r.parse(urllib.request.urlopen(req, timeout=20).read().decode("utf8", "ignore").splitlines())
        except Exception:
            r.parse([])
        _robots[root] = r
    if not _robots[root].can_fetch(UA, url):
        raise PermissionError("robots.txt disallows " + url)
    time.sleep(1)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=30).read(2_000_000).decode("utf8", "ignore")

def text(s):
    s = re.sub(r"(?s)<(script|style|nav|header|footer)\b.*?</\1>", " ", s)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())

def iso(s):
    if re.match(r"20\d\d-", s):
        return s
    w = re.findall(r"[A-Za-z]+|\d+", s)
    try:
        m, d = (w[0], w[1]) if w[0].isalpha() else (w[1], w[0])
        return dt.date(int(w[2]), MON.index(m[:3].lower()) + 1, int(d)).isoformat()
    except (ValueError, IndexError):
        return ""

def find(label, t):
    m = re.search(r"(?:%s)\s*(?:date)?\s*[:\-–]?\s*(?:\w+day,? )?%s" % (label, DATE), t, re.I)
    return iso(m.group(1)) if m else ""

def items(mode, url, pattern):
    raw = fetch(url)
    if mode == "wp":
        for p in json.loads(raw):
            yield text(p["title"]["rendered"]), p["link"], text(p["content"]["rendered"])
    elif mode == "rss":
        for i in re.findall(r"(?s)<item>(.*?)</item>", raw):
            g = lambda k: (re.search(r"(?s)<%s>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</%s>" % (k, k), i) or [0, ""])[1]
            yield text(g("title")), g("link"), text(g("content:encoded") or g("description"))
    elif mode == "page":
        yield text((re.search(r"(?s)<title>(.*?)</title>", raw) or [0, url])[1]), url, text(raw)
    else:
        links = {urljoin(url, h.split("?")[0]) for h in re.findall(r'href="([^"]+)"', raw)}
        for u in sorted(l for l in links if re.search(pattern, l))[:30]:
            try:
                page = fetch(u)
            except Exception as e:
                print("skip", u, e); continue
            title = (re.search(r"(?s)<h1[^>]*>(.*?)</h1>", page) or re.search(r"(?s)<title>(.*?)</title>", page) or [0, u])[1]
            yield text(title), u, text(page)

def main():
    try:
        db = json.load(open("opportunities.json"))
    except (OSError, ValueError):
        db = {"items": []}
    known = {i["url"]: i for i in db["items"]}
    today = dt.date.today().isoformat()
    report = {}
    for kind, mode, url, pattern in SOURCES:
        n = 0
        try:
            for title, link, body in items(mode, url, pattern):
                if not link.startswith("http") or not re.search(WORDS, title + " " + body[:4000], re.I):
                    continue
                new = {"title": title[:160], "url": link, "type": kind,
                       "deadline": find("deadline|apply by|applications? (?:close|due)s?|closes|closing", body),
                       "opens": find("applications? opens?|opens|opening", body),
                       "about": body[:220]}
                old = known.get(link)
                if old:
                    if new["deadline"] and old.get("deadline") and new["deadline"] != old["deadline"]:
                        old.setdefault("log", []).append(f"{today}: deadline moved from {old['deadline']} to {new['deadline']}")
                    old.update({k: v for k, v in new.items() if v})
                    old["last_seen"] = today
                else:
                    known[link] = dict(new, first_seen=today, last_seen=today, log=[f"{today}: first seen"])
                n += 1
            report[url] = f"{n} relevant"
        except Exception as e:
            report[url] = f"failed: {e}"[:140]
        print(url, "->", report[url])
    db = {"checked": today, "sources": report, "items": sorted(known.values(), key=lambda i: i.get("deadline") or "9999")}
    json.dump(db, open("opportunities.json", "w"), indent=1)
    ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//femishonuga//opportunities//EN"]
    for i in db["items"]:
        for key, word in (("opens", "Opens"), ("deadline", "Deadline")):
            if i.get(key, "") >= today:
                name = i["title"].replace("\\", "").replace(",", "\\,").replace(";", "\\;")
                ics += ["BEGIN:VEVENT", f"UID:{key}-{abs(hash(i['url']))}@femishonuga.com", f"DTSTAMP:{today.replace('-', '')}T000000Z",
                        f"DTSTART;VALUE=DATE:{i[key].replace('-', '')}", f"SUMMARY:{word}: {name}", f"URL:{i['url']}", "END:VEVENT"]
    open("opportunities.ics", "w", newline="").write("\r\n".join(ics + ["END:VCALENDAR"]) + "\r\n")

if __name__ == "__main__":
    main()
