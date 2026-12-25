# How the wiki works

The pages are still plain HTML files that you edit by hand. These parts are not typed by hand:

- the **sidebar** (the `<nav>` columns next to the logo) and the **page tree on
  `sitemap.html`**, which come from **`wiki/lexicon.txt`**,
- the **index** (`all.html`) and the **link previews**, which come from the `<meta>` tags
  at the top of each page,
- the **dream** in the comment at the top of every page, which comes from `dd.html` and
  `lbse.html`,
- **`html-list.txt`** and the **web map**.

One script, **`build.py`** in the main folder, writes all of them.

The idea comes from [XXIIVV's oscean](https://github.com/XXIIVV/oscean): one list of
pages, where each page's place in the list decides its sidebar.

---

## The everyday routine

1. Edit your pages and/or `wiki/lexicon.txt`.
2. Commit and push like you always have:

   ```sh
   git add -A && git commit -m "update wiki" && git push
   ```

GitHub runs `build.py` on every push and publishes the result, so the live site is
always up to date.

To see the result first, or to update the copies on your computer, run it yourself:

```sh
cd ~/Desktop/femishonuga.com
python3 build.py             # everything
python3 build.py --no-map    # everything but the web map (takes under a second)
python3 build.py --serve     # everything, then open the web map
```

It edits the HTML files themselves. There is no `dist/` folder. GitHub does not send its
copies back to you, so your files change only when you run it.

---

## The tags at the top of a page

```html
<title>codex &mdash; steel horn</title>
<meta name="description" content="One line about the page.">
<meta name="keywords" content="speakers, architecture">
<meta name="page-type" content="sound work">
<meta name="year" content="2026">
<meta name="status" content="archive">
```

- **title** and **description** are what search results and link previews show. The preview
  picture is the first image on the page that isn't a logo.
- **keywords** are the themes: `ritual`, `spatial sound`, `speakers`, `dreams`,
  `cybernetics`, `instruments`, `architecture`. Use as many as fit, or leave the line out.
- **page-type** puts the page on the index. A page without it stays off. The types so far:
  architecture, log, music, photography, research, software, sound work, visual, wiki,
  workshop, writing.
- **year** and **status** are optional. `archive` marks the page as archived on the index.

Don't edit the `og:` lines. They are copies of the title and description.

## Incoming links

Type these by hand, at most 3 per page, near the end of the page:

```html
<p class="incoming"><b>incoming</b> <a href="sadnoise.html">sadnoise</a></p>
```

## Dreams

Every page gets one dream from `dd.html` or `lbse.html`. A page keeps its dream until you
write a new one that wins the draw, so a new entry changes only a few pages. Entries that
aren't dreams are left out with `SKIP_DREAMS` near the top of `build.py`.

---

## lexicon.txt

One line per page:

```
file.html  sidebar label | sitemap label
```

**Indent** a line (2 spaces) under another page to make it a sub-page:

```
../index.html  home
  index.html  wiki homepage
    audio.html  audio
      sadnoise.html  sadnoise
        shows.html  shows
    visual.html  visual
      pp.html  others portfolios
        mgb.html  Martin Baggarly
          anne.html  Anne Helm
```

Here `anne.html` is a sub-page of `mgb.html`, which is under `pp.html`, which is
under the `visual` category.

- **Labels.** The text after the file name is what shows in the sidebar. If you add
  `| a longer name`, the longer name is used on the sitemap only. That keeps the
  sidebar short:

  ```
  sfm.html  spaces for mediation | Spaces for Mediation, April 2023
  ```

- **Categories.** The pages directly under `index.html` are the top row of every
  sidebar (audio, textiles, architecture, visual, research, internal). Change their
  order in the file to change the order on the site.
- **Order.** Pages appear in the sidebar and sitemap in the order they are listed.
- **Headings.** A line starting with `:` puts a small heading on the sitemap only:

  ```
  : Thesis
  ```

- **Notes.** Lines starting with `#` are ignored.
- **Same page in two places.** List it normally where it belongs. In the other
  place, start the line with `= `. The page's own sidebar follows the normal line,
  and the `=` line just adds a link:

  ```
  research.html  research
    thesis.html  undergrad thesis
  arch.html  architecture
    = thesis.html  thesis research
  ```

- **On the sitemap but not in the sidebar.** Start the line with `~ `. The page
  stays on the sitemap, and any links to it you typed into pages stay as they are:

  ```
  hardware.html  hardware
    ~ speakerstuff.html  Speaker DIY inspiration
  ```

- **Left off the sitemap.** Start the line with `! `:

  ```
  ! links/html.html
  ```

- **Paths** are relative to the `wiki/` folder. Use `../` for pages on the main site
  (`../speakers.html`) and `folder/page.html` for pages in a subfolder. Anchors
  (`places.html#sac`) and other files (`oya.pdf`) are fine too. They show up as
  links, and the script doesn't edit them.

---

## Adding a new wiki page

1. Copy `wiki/_template.html` and rename it, for example `wiki/newthing.html`.
2. Fill in the title, the `<meta>` tags and the content. Leave `<nav></nav>` empty; the
   script fills it in.
3. Add one line to `lexicon.txt`, indented under its parent:

   ```
       mgb.html  Martin Baggarly
         anne.html  Anne Helm
         newthing.html  new thing
   ```

4. Push, or run `python3 build.py`.

The new page gets its sidebar. Martin Baggarly's sidebar and its sibling pages'
sidebars now link to it, and it shows up on the sitemap. You never open those
other files.

If you skip step 3, the page still gets on the sitemap, under the first page that links
to it. It just isn't in any sidebar.

**Moving a page** means changing its indentation or moving its line. **Removing a
page** from the wiki means deleting its line. Then run the script.

---

## What the script checks

Each time it runs, the script prints:

- **Updated N file(s):** which files it changed. Running it twice in a row changes nothing.
- **Broken links:** any link on a wiki page to a file that doesn't exist.
- **More than 3 incoming links.**
- **Wiki pages without a description or page-type**, and **empty wiki pages**.
- **Not linked from any page:** pages that nothing on the site links to.
- **WARNING ... listed twice:** a page listed twice without `=`.

If a line in `lexicon.txt` points to a file that doesn't exist, or it can't make
sense of a line, the script prints an **ERROR** and leaves the sidebars and the
sitemap as they were. Fix the line it names and run it again.

`python3 build.py -v` also lists the pages that were put on the sitemap automatically.

---

## Rules the script follows (so nothing surprises you)

- It only replaces a plain `<nav>...</nav>` block, and only on pages that use
  `main.css`. A `<nav class="...">` is treated as the page's own menu and left
  alone. For example, `instsh.html` keeps its Sound Work / Shows jump links.
- Pages with no `<nav>` at all are left alone. Those are the pages with their own
  custom design, like `c.html` and `he.html`. They still appear in their parent's
  sidebar and on the sitemap.
- On `sitemap.html` and `all.html`, it only replaces what sits between the
  `<!-- ... generated by build.py ... -->` comment and `<!-- /sitemap -->` or
  `<!-- /index -->`. Everything else on those pages you can edit normally.
- **Don't hand-edit the sidebars or the sitemap tree.** The next run overwrites
  those edits. Change `lexicon.txt` instead.

### How the sidebar columns are chosen

- **First column:** always the categories. The one you're in is in *italics*.
- **If the page has sub-pages:** the page and its siblings (the page in
  *italics*), then its sub-pages.
- **If the page has no sub-pages:** its parent's level (the parent in
  *italics*), then the page and its siblings.

These match the hand-made sidebars the wiki already had.

---

## Requirements

Python 3, which is already on your Mac (`python3 --version` to check). The script
uses nothing else: no packages, no installs.
