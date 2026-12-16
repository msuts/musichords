"""Build the MusiChords HTML pages from the plain-text files in _content/.

    python _build.py          rebuild index.html and every artist page
    python _build.py --check  change nothing; exit 1 if any page is out of date

Only the .html pages are generated. The chord charts (chords/**/*.txt) are
published as they are and this script never touches them.

Files whose names start with "_" (this script, _content/) are skipped by
GitHub Pages, so they never appear on the live site.

CONTENT FORMAT
--------------
Every file starts with "key: value" header lines, then one blank line, then
the body. Text is used as HTML, so <i>...</i> works, and a literal & should
be written &amp;.

_content/<slug>.txt becomes chords/<slug>/<slug>.html

    title: Ben Folds                  browser tab: "MusiChords - Ben Folds"
    heading: Ben Folds                optional, the big heading (default: title)
    description: Explore chord ...    the meta description
    spacing: 2                        <br> tags before "Back to Homepage"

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
Every build reports song links that point to a missing file (and then exits
with status 1, after writing the pages) and chord .txt files that no page
links to.
"""

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, '_content')

ARTIST_KEYS = {'title', 'heading', 'description', 'spacing'}
INDEX_KEYS = {'title', 'description'}
INDEX_SECTIONS = ['Welcome', 'Latest Updates', 'Artists', 'Links']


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
    try:
        spacing = int(header.get('spacing', '2'))
    except ValueError:
        raise ContentError(f'{name}: spacing must be a number')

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
        + ('        ' + '<br>' * spacing + '\n' if spacing else '')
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


def main(argv):
    check = '--check' in argv
    try:
        pages, problems = build()
    except ContentError as e:
        print(f'ERROR  {e}', file=sys.stderr)
        return 2

    stale = []
    for path, text in pages.items():
        old = None
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                old = f.read()
        if old != text:
            stale.append(os.path.relpath(path, ROOT))
            if not check:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(text)

    for p in problems:
        print(p)
    if check:
        for s in stale:
            print(f'OUT OF DATE  {s}')
        print('All pages up to date.' if not stale else
              f'{len(stale)} page(s) out of date: run python _build.py')
    else:
        print(f'Wrote {len(stale)} of {len(pages)} pages.' if stale else
              f'All {len(pages)} pages already up to date.')

    broken = any(p.startswith('BROKEN') for p in problems)
    return 1 if (broken or (check and stale)) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
