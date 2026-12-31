# FEMI // TERMINAL

A keyboard-driven, text-first reader for [femishonuga.com](https://femishonuga.com).
It lets visitors explore the existing website from a terminal without a graphical
browser. Pages are fetched from the live site and converted to readable text;
images are represented by their alt text, and links are listed by number.

## Run

Requires Python 3.9+ and a network connection. No third-party packages.

```sh
git clone https://github.com/femifleming/femishonuga.com.git
cd femishonuga.com/terminal
python3 femi.py
```

Or run directly without cloning:

```sh
curl -fsSL https://raw.githubusercontent.com/femifleming/femishonuga.com/terminal-edition/terminal/femi.py -o femi.py
python3 femi.py
```

## Controls

- `j` / `k` or arrow keys: scroll
- `Page Up` / `Page Down`: scroll by a screen
- `g` / `G`: top / bottom
- `Enter`: enter a link number from the link index
- `b`: previous page
- `r`: reload current page
- `q` or `Esc`: quit

The terminal edition is a separate reading interface. It does not modify the
design or content of the regular website. It intentionally keeps the original
site's pages as the source of truth, so new and edited pages can be explored
without maintaining a second content archive.
