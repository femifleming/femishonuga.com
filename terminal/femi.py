#!/usr/bin/env python3
"""A small, dependency-free terminal reader for femishonuga.com."""

from __future__ import annotations

import curses
import re
import textwrap
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

BASE = "https://femishonuga.com"
START = BASE + "/"
WIDTH = 88
UA = "FemiTerminal/1.0 (+https://github.com/femifleming/femishonuga.com)"


class PageParser(HTMLParser):
    BLOCKS = {"p", "div", "section", "article", "main", "header", "footer",
              "nav", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5",
              "pre", "blockquote", "br", "hr", "tr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = []
        self.links = []
        self.buf = []
        self.active_link = None
        self.skip = 0
        self.title = ""
        self.in_title = False

    def flush(self):
        value = re.sub(r"\\s+", " ", "".join(self.buf)).strip()
        if value:
            self.lines.append(value)
        self.buf = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style", "noscript", "svg"):
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = True
        if tag in self.BLOCKS:
            self.flush()
        if tag == "a" and attrs.get("href"):
            self.active_link = len(self.links) + 1
            self.links.append((attrs["href"], ""))
            self.buf.append(" [")
        if tag == "img":
            alt = attrs.get("alt", "").strip()
            if alt:
                self.buf.append("[image: " + alt + "] ")
        if tag == "hr":
            self.lines.append("-" * 52)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg"):
            if self.skip:
                self.skip -= 1
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = False
        if tag == "a" and self.active_link:
            label = re.sub(r"\\s+", " ", "".join(self.buf)).strip()
            self.links[self.active_link - 1] = (
                self.links[self.active_link - 1][0], label
            )
            self.buf.append(f" #{self.active_link}]")
            self.active_link = None
        if tag in self.BLOCKS:
            self.flush()

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_title:
            self.title += data
        else:
            self.buf.append(data)


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=18) as response:
        content_type = response.headers.get("Content-Type", "")
        if "text/html" not in content_type:
            return None, "This resource is not an HTML page."
        raw = response.read(3_000_000).decode("utf-8", "replace")
    parser = PageParser()
    parser.feed(raw)
    parser.flush()
    return parser, None


def resolve(href, current):
    target = urllib.parse.urljoin(current, href)
    parts = urllib.parse.urlsplit(target)
    if parts.scheme not in ("http", "https"):
        return None
    if parts.netloc.lower() not in ("femishonuga.com", "www.femishonuga.com"):
        return target
    return urllib.parse.urlunsplit(("https", "femishonuga.com",
                                    parts.path or "/", parts.query, parts.fragment))


def wrap_page(parser, width, current_url):
    result = []
    title = parser.title.strip() or "femishonuga.com"
    result.extend(["", title, "=" * min(len(title), width - 2), ""])
    for paragraph in parser.lines:
        if paragraph.startswith("-" * 20):
            result.append(paragraph[:width])
            continue
        result.extend(textwrap.wrap(paragraph, width=max(20, width - 2),
                                    replace_whitespace=True,
                                    drop_whitespace=True) or [""])
        result.append("")
    result += ["", "LINK INDEX", "-" * 10]
    for number, (href, label) in enumerate(parser.links, 1):
        destination = resolve(href, current_url)
        result.append(f"[{number:>3}] {label or href}  ->  {destination or href}")
    return result


def app(stdscr):
    curses.curs_set(0)
    stdscr.keypad(True)
    curses.use_default_colors()
    history = []
    current = START
    parser = None
    rows = []
    offset = 0
    status = "Connecting to femishonuga.com..."
    selected_link = 1

    def load(url):
        nonlocal parser, rows, current, offset, status, selected_link
        try:
            parsed, error = fetch(url)
            if error:
                status = error
                return
            parser = parsed
            current = url
            rows = wrap_page(parser, max(40, curses.COLS - 5), url)
            offset = 0
            selected_link = 1
            status = f"Loaded {url}"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            status = f"Network error: {exc}"

    load(current)
    while True:
        height, width = stdscr.getmaxyx()
        view_height = max(1, height - 3)
        stdscr.erase()
        header = " FEMI SHONUGA-FLEMING   /   TERMINAL EDITION"
        stdscr.addnstr(0, 0, header, width - 1, curses.A_BOLD)
        stdscr.addnstr(1, 0, current, width - 1)
        max_offset = max(0, len(rows) - view_height)
        offset = min(max(offset, 0), max_offset)
        for i, line in enumerate(rows[offset:offset + view_height]):
            stdscr.addnstr(i + 2, 1, line, max(1, width - 3))
        footer = " j/k or ↑/↓ scroll   Enter: open link number   b: back   r: reload   q: quit "
        stdscr.addnstr(height - 1, 0, footer, width - 1, curses.A_REVERSE)
        stdscr.addnstr(height - 2, 0, status, width - 1)
        stdscr.refresh()

        key = stdscr.getch()
        if key in (ord("q"), 27):
            break
        elif key in (ord("j"), curses.KEY_DOWN):
            offset += 1
        elif key in (ord("k"), curses.KEY_UP):
            offset -= 1
        elif key == curses.KEY_NPAGE:
            offset += view_height
        elif key == curses.KEY_PPAGE:
            offset -= view_height
        elif key == ord("g"):
            offset = 0
        elif key == ord("G"):
            offset = max_offset
        elif key == ord("r"):
            load(current)
        elif key in (ord("b"), curses.KEY_BACKSPACE, 127):
            if history:
                load(history.pop())
        elif key in (10, 13, curses.KEY_ENTER):
            curses.echo()
            stdscr.addnstr(height - 2, 0, "Open link number: ", width - 1)
            try:
                value = stdscr.getstr(height - 2, 18, 8).decode("ascii", "ignore")
                number = int(value.strip())
                if parser and 1 <= number <= len(parser.links):
                    href = parser.links[number - 1][0]
                    destination = resolve(href, current)
                    if destination is None:
                        status = f"Unsupported link: {href}"
                    elif urllib.parse.urlsplit(destination).netloc != "femishonuga.com":
                        status = f"External link: {destination}"
                    else:
                        history.append(current)
                        load(destination)
                else:
                    status = "No link with that number."
            except ValueError:
                status = "Enter a link number."
            finally:
                curses.noecho()


def main():
    try:
        curses.wrapper(app)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
