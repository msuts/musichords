"""Build the MusiChords HTML pages from the plain-text files in _content/.

    python _build.py              write index.html and every artist page, so
                                  you can preview the site by opening
                                  index.html in a browser
    python _build.py --check      report problems only; write nothing
    python _build.py --site DIR   write the pages, then copy the public site
                                  into DIR (what the deploy workflow does)

Only the .html pages are generated, and they are not committed to git
(see .gitignore): GitHub Actions builds them on every push. The chord charts
(chords/**/*.txt) are published as they are and this script never touches
them.

THE PUBLIC SITE
---------------
--site copies exactly these into DIR: index.html, styles.css, CNAME,
LICENSE, and everything under chords/ (artist pages and charts). Nothing
else is published: not this script, _content/, README.md or .github/.

CONTENT FORMAT
--------------
Every file starts with "key: value" header lines, then one blank line, then
the body. Text is used as HTML, so <i>...</i> works, and a literal & should
be written &amp;.

_content/<slug>.txt becomes chords/<slug>/<slug>.html

    title: Ben Folds                  browser tab: "MusiChords - Ben Folds"
    heading: Ben Folds                optional, the big heading (default: title)
    description: Explore chord ...    the meta description

    ## Ben Folds Five                 an album column
    Boxing | ben-folds-five/boxing.txt
    Jackson Cannery | ben-folds-five/jackson-cannery.txt

    ## Lonely Avenue
    Password | lonely-avenue/password.txt

  Each song line is "Link text | file", with the file path relative to the
  artist's folder. A file with no "## " album headings becomes a single
  plain list (like Christmas and One-Offs). Songs and albums appear in the
  order you write them.

_content/index.txt becomes index.html

    title / description               header, as above
    ## Welcome                        one paragraph per line
    ## Latest Updates                 one list item per line
    ## Artists                        "Link text | slug", one per line;
                                      a line with just "-" adds a gap
    ## Links                          "Link text | url", one per line

CHECKS
------
Every build reports song links that point to a missing file (BROKEN; the
build exits with status 1 and --site publishes nothing) and chord .txt files
that no page links to (UNLINKED; a warning only).
"""

import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, '_content')

ARTIST_KEYS = {'title', 'heading', 'description'}
INDEX_KEYS = {'title', 'description'}
INDEX_SECTIONS = ['Welcome', 'Latest Updates', 'Artists', 'Links']
SITE_ROOT_FILES = ['index.html', 'styles.css', 'CNAME', 'LICENSE']
REQUIRED_ROOT_FILES = ['index.html', 'styles.css', 'CNAME']


class ContentError(Exception):
    pass


# ---------------------------------------------------------------- parsing

def read_content(path, allowed_keys):
    """Return (header dict, list of (section name or None, [lines]))."""
    name = rel(path)
    with open(path, encoding='utf-8-sig') as f:
        lines = [line.rstrip() for line in f]

    header = {}
    i = 0
    while i < len(lines) and lines[i].strip():
        key, sep, value = lines[i].partition(':')
        key = key.strip().lower()
        if not sep or key not in allowed_keys:
            raise ContentError(f'{name}:{i + 1}: expected one of '
                               f'{", ".join(sorted(allowed_keys))}: "{lines[i]}"')
        header[key] = value.strip()
        i += 1

    sections = []
    current = None
    for n, line in enumerate(lines[i:], start=i + 1):
        if line.startswith('## '):
            current = (line[3:].strip(), [])
            sections.append(current)
        elif line.strip():
            if current is None:
                current = (None, [])
                sections.append(current)
            current[1].append((n, line.strip()))
    return header, sections


def split_link(name, n, line):
    text, sep, target = line.rpartition(' | ')
    if not sep or not text.strip() or not target.strip():
        raise ContentError(f'{name}:{n}: expected "Link text | target": "{line}"')
    return text.strip(), target.strip()


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


def attr(value):
    return value.replace('"', '&quot;')


# ---------------------------------------------------------------- templates

def head(title, description, stylesheet):
    return (
        '<!DOCTYPE html>\n'
        '<html lang="en">\n'
        '<head>\n'
        '    <meta charset="UTF-8">\n'
        '    <meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f'    <title>{title}</title>\n'
        f'    <meta name="description" content="{attr(description)}">\n'
        f'    <link rel="stylesheet" href="{stylesheet}">\n'
        '</head>\n'
    )


def artist_page(slug, header, sections, problems):
    name = f'_content/{slug}.txt'
    for key in ('title', 'description'):
        if key not in header:
            raise ContentError(f'{name}: missing "{key}:" line')
    folder = os.path.join(ROOT, 'chords', slug)
    linked = set()

    def song_items(items, indent):
        out = []
        for n, line in items:
            text, target = split_link(name, n, line)
            path = os.path.normpath(os.path.join(folder, target))
            linked.add(path)
            if not os.path.isfile(path):
                problems.append(f'BROKEN  {name}:{n}: "{target}" does not exist')
            out.append(f'{indent}<li><a href="{attr(target)}">{text}</a></li>\n')
        return ''.join(out)

    albums = [s for s in sections if s[0] is not None]
    body = []
    if albums:
        if any(s[0] is None for s in sections):
            raise ContentError(f'{name}: songs listed before the first "## Album" line')
        body.append('        <div class="columns">\n')
        for album, items in albums:
            body.append('            <div class="column">\n'
                        f'                <h3>{album}</h3>\n'
                        '                <ul>\n')
            body.append(song_items(items, ' ' * 20))
            body.append('                </ul>\n'
                        '            </div>\n')
        body.append('        </div>\n')
    else:
        items = [item for _, lines in sections for item in lines]
        body.append('        <ul>\n')
        body.append(song_items(items, ' ' * 12))
        body.append('        </ul>\n')

    page = (
        head(f'MusiChords - {header["title"]}', header['description'], '../../styles.css')
        + '<body>\n'
        '    <div id="container" class="artist-page">\n'
        '        <h1>MusiChords</h1>\n'
        f'        <h2>{header.get("heading", header["title"])}</h2>\n'
        '\n'
        + ''.join(body)
        + '\n'
        '        <div class="back-button">\n'
        '            <a href="../../index.html">Back to Homepage</a>\n'
        '        </div>\n'
        '    </div>\n'
        '</body>\n'
        '</html>\n'
    )

    for dirpath, _, files in os.walk(folder):
        for f in files:
            path = os.path.normpath(os.path.join(dirpath, f))
            if f.endswith('.txt') and path not in linked:
                problems.append(f'UNLINKED  {rel(path)} (not on {slug}.html)')
    return page


def index_page(header, sections, artist_slugs, problems):
    name = '_content/index.txt'
    for key in ('title', 'description'):
        if key not in header:
            raise ContentError(f'{name}: missing "{key}:" line')
    found = {s: items for s, items in sections}
    for s in found:
        if s not in INDEX_SECTIONS:
            raise ContentError(f'{name}: unknown section "## {s}" '
                               f'(expected: {", ".join(INDEX_SECTIONS)})')

    welcome = ''.join(f'            <p>{line}</p>\n' for _, line in found.get('Welcome', []))
    updates = ''.join(f'                <li>{line}</li>\n' for _, line in found.get('Latest Updates', []))

    artists = []
    listed = set()
    for n, line in found.get('Artists', []):
        if line == '-':
            artists.append('                <br>\n')
            continue
        text, slug = split_link(name, n, line)
        listed.add(slug)
        if slug not in artist_slugs:
            problems.append(f'BROKEN  {name}:{n}: no _content/{slug}.txt for "{text}"')
        artists.append(f'                <li><a href="chords/{slug}/{slug}.html">{text}</a></li>\n')
    for slug in sorted(set(artist_slugs) - listed):
        problems.append(f'UNLINKED  chords/{slug}/{slug}.html (not in the homepage Artists list)')

    links = []
    for n, line in found.get('Links', []):
        text, url = split_link(name, n, line)
        links.append(f'            <p><a href="{attr(url)}" target="_blank" '
                     f'rel="noopener noreferrer">{text}</a></p>\n')

    return (
        head(header['title'], header['description'], 'styles.css')
        + '<body>\n'
        '    <div id="container" class="index-page">\n'
        '        <h1>MusiChords</h1>\n'
        '        <div class="blurb">\n'
        + welcome
        + '        </div>\n'
        '        <div class="latest-updates">\n'
        '            <h2>Latest Updates</h2>\n'
        '            <ul>\n'
        + updates
        + '            </ul>\n'
        '        </div>\n'
        '        <div class="artists-list">\n'
        '            <h2>Artists</h2>\n'
        '            <ul>\n'
        + ''.join(artists)
        + '            </ul>\n'
        '        </div>\n'
        '        <br>\n'
        '        <div class="contact-button">\n'
        + ''.join(links)
        + '        </div>\n'
        '    </div>\n'
        '</body>\n'
        '</html>\n'
    )


# ---------------------------------------------------------------- main

def build():
    """Return ({output path: html}, [problems])."""
    problems = []
    pages = {}
    slugs = sorted(f[:-4] for f in os.listdir(CONTENT)
                   if f.endswith('.txt') and f != 'index.txt')
    for slug in slugs:
        header, sections = read_content(os.path.join(CONTENT, slug + '.txt'), ARTIST_KEYS)
        out = os.path.join(ROOT, 'chords', slug, slug + '.html')
        pages[out] = artist_page(slug, header, sections, problems)
    header, sections = read_content(os.path.join(CONTENT, 'index.txt'), INDEX_KEYS)
    pages[os.path.join(ROOT, 'index.html')] = index_page(header, sections, slugs, problems)
    return pages, problems


def assemble_site(out, pages):
    """Copy the public files into `out`, then check the result."""
    out = os.path.abspath(out)
    if os.path.exists(out) and os.listdir(out):
        raise ContentError(f'{out} already exists and is not empty; remove it first')
    copied = []
    for name in SITE_ROOT_FILES:
        src = os.path.join(ROOT, name)
        if os.path.isfile(src):
            copied.append(name)
    chords = os.path.join(ROOT, 'chords')
    for dirpath, dirnames, files in os.walk(chords):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(('_', '.')))
        for f in sorted(files):
            if not f.startswith(('_', '.')):
                copied.append(rel(os.path.join(dirpath, f)))
    for name in copied:
        dest = os.path.join(out, *name.split('/'))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, *name.split('/')), dest)

    # Check the result, so a mistake fails the deploy instead of the site.
    errors = []
    for name in REQUIRED_ROOT_FILES:
        if not os.path.isfile(os.path.join(out, name)):
            errors.append(f'{name} is missing from the site')
    for page in pages:
        if not os.path.isfile(os.path.join(out, rel(page))):
            errors.append(f'{rel(page)} is missing from the site')
    charts = 0
    for dirpath, dirnames, files in os.walk(chords):
        for f in files:
            if f.endswith('.txt'):
                charts += 1
                if not os.path.isfile(os.path.join(out, os.path.relpath(dirpath, ROOT), f)):
                    errors.append(f'{rel(os.path.join(dirpath, f))} is missing from the site')
    for dirpath, dirnames, files in os.walk(out):
        for name in dirnames + files:
            if name.startswith(('_', '.')):
                errors.append(f'{os.path.relpath(os.path.join(dirpath, name), out)} '
                              'should not be published')
    if errors:
        raise ContentError('site check failed:\n  ' + '\n  '.join(errors))
    print(f'Site: {len(copied)} files ({len(pages)} pages, {charts} charts) in {out}')


def main(argv):
    check = '--check' in argv
    site = None
    if '--site' in argv:
        i = argv.index('--site')
        if i + 1 >= len(argv):
            print('ERROR  --site needs a folder name', file=sys.stderr)
            return 2
        site = argv[i + 1]
    try:
        pages, problems = build()
    except ContentError as e:
        print(f'ERROR  {e}', file=sys.stderr)
        return 2

    for p in problems:
        print(p)
    if any(p.startswith('BROKEN') for p in problems):
        print('Build stopped: fix the BROKEN lines above.', file=sys.stderr)
        if not check:
            write_pages(pages)
        return 1
    if check:
        print(f'No problems found in {len(pages)} pages.')
        return 0

    written = write_pages(pages)
    print(f'Wrote {written} of {len(pages)} pages.' if written else
          f'All {len(pages)} pages already up to date.')
    if site:
        try:
            assemble_site(site, pages)
        except ContentError as e:
            print(f'ERROR  {e}', file=sys.stderr)
            return 3
    return 0


def write_pages(pages):
    written = 0
    for path, text in pages.items():
        old = None
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                old = f.read()
        if old != text:
            written += 1
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
    return written


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
