"""Start a new chord chart and list it on its artist page.

    python _new.py <artist-slug> "<Album>" "<Song Title>" [options]

    --year 1977            year for the chart header (default: a YEAR
                           placeholder to fill in)
    --artist "Name"        artist name for the chart header and, for a new
                           artist, the page title (default: the title in
                           _content/<artist-slug>.txt, or the slug in
                           title case for a new artist)
    --update "text"        add a line to the top of Latest Updates on the
                           homepage, keeping the newest 5

Example:

    python _new.py billy-joel "52nd Street" "Honesty" --year 1978

This
  1. creates chords/billy-joel/52nd-street/honesty.txt containing
         HONESTY by BILLY JOEL
         From the album 52ND STREET (1978)
  2. adds "Honesty | 52nd-street/honesty.txt" under "## 52nd Street" in
     _content/billy-joel.txt (in alphabetical position if that album's list
     is already alphabetical, otherwise at the end)
  3. rebuilds the pages with _build.py

An album that is not on the page yet gets a new "## Album" heading, placed
before "## Miscellaneous" if there is one. The album is matched by its
heading or by its folder name, so "The Sound of the Life of the Mind" finds
the "Sound of the Life" heading. An album called Miscellaneous uses the misc/
folder and the chart gets no "From the album" line.

An artist with no _content file yet gets one (with a description to edit
later), its chords/ folder, and a line in the homepage Artists list in
alphabetical order.

Christmas and One-Offs are single lists with no albums: add those by hand.
"""

import argparse
import os
import re
import sys
import unicodedata

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, '_content')
MISC = {'miscellaneous', 'misc'}


class Refused(Exception):
    pass


def slugify(text):
    """'I'll Bet He's Nice' -> 'ill-bet-hes-nice', the naming the site uses.
    Parenthesised notes are dropped, except "(intro only)" / "(solo only)",
    which become a suffix: 'Landed (intro only)' -> 'landed-intro'."""
    only = re.search(r'\(\s*(\w+)\s+only\s*\)', text, re.I)
    text = re.sub(r'\([^)]*\)', ' ', text)
    if only:
        text += ' ' + only.group(1)
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c)).casefold()
    text = text.replace('&', ' and ')
    text = re.sub(r"['’\".]", '', text)
    return re.sub(r'[^a-z0-9]+', '-', text).strip('-')


def sort_key(text):
    text = text.casefold()
    return text[4:] if text.startswith('the ') else text


def read_lines(path):
    with open(path, encoding='utf-8-sig') as f:
        return f.read().splitlines()


def write_lines(path, lines):
    while lines and not lines[-1].strip():
        lines.pop()
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def body_start(lines):
    """Index of the first line after the header block."""
    i = 0
    while i < len(lines) and lines[i].strip():
        i += 1
    return i


def header_value(lines, key):
    for line in lines[:body_start(lines)]:
        k, _, v = line.partition(':')
        if k.strip().lower() == key:
            return v.strip()
    return None


def sections(lines, start):
    """[(heading, heading index, [entry indexes])] for '## ' sections."""
    found = []
    for i in range(start, len(lines)):
        line = lines[i]
        if line.startswith('## '):
            found.append((line[3:].strip(), i, []))
        elif line.strip() and found:
            found[-1][2].append(i)
    return found


def entry_target(line):
    return line.rpartition(' | ')[2].strip()


def insert_sorted(lines, indexes, new_line, text):
    """Insert new_line among the entry lines at `indexes`: in alphabetical
    position if they are alphabetical already, otherwise after the last."""
    titles = [sort_key(lines[i].rpartition(' | ')[0]) for i in indexes]
    pos = indexes[-1] + 1
    if titles == sorted(titles):
        for i, t in zip(indexes, titles):
            if sort_key(text) < t:
                pos = i
                break
    lines.insert(pos, new_line)


def add_to_artist(slug, album, title, artist):
    """Add the song line to _content/<slug>.txt. Returns (chart path relative
    to chords/<slug>/, artist name, album is misc, created new artist)."""
    path = os.path.join(CONTENT, slug + '.txt')
    created = not os.path.exists(path)
    is_misc = album.casefold() in MISC

    if created:
        artist = artist or ' '.join(w.capitalize() for w in slug.split('-'))
        lines = [f'title: {artist}',
                 f'description: Explore chord charts for songs by {artist}, '
                 f"including tracks from '{album}'.",
                 '']
    else:
        lines = read_lines(path)
        artist = artist or header_value(lines, 'title')

    start = body_start(lines)
    found = sections(lines, start)
    if not found and any(l.strip() for l in lines[start:]):
        raise Refused(f'_content/{slug}.txt is a single list with no albums; '
                      'add this song by hand.')

    def bare(slug_text):
        return slug_text[4:] if slug_text.startswith('the-') else slug_text

    match = None
    for heading, h_index, entries in found:
        folders = {os.path.dirname(entry_target(lines[i])) for i in entries}
        if (bare(slugify(heading)) == bare(slugify(album))
                or bare(slugify(album)) in {bare(f) for f in folders}
                or (is_misc and heading.casefold() in MISC)):
            match = (heading, h_index, entries, folders)
            break

    if match and len(match[3]) == 1 and '' not in match[3]:
        folder = next(iter(match[3]))
    else:
        folder = 'misc' if is_misc else slugify(album)
    target = f'{folder}/{slugify(title)}.txt'

    for line in lines[start:]:
        if line.strip() and not line.startswith('## ') and entry_target(line) == target:
            raise Refused(f'_content/{slug}.txt already lists {target}')

    new_line = f'{title} | {target}'
    if match and match[2]:
        insert_sorted(lines, match[2], new_line, title)
    elif match:
        lines.insert(match[1] + 1, new_line)
    else:
        block = [f'## {album}', new_line, '']
        misc = [h for h in found if h[0].casefold() in MISC]
        if misc and not is_misc:
            at = misc[0][1]
        else:
            while lines and not lines[-1].strip():
                lines.pop()
            lines.append('')
            at = len(lines)
        lines[at:at] = block

    write_lines(path, lines)
    return target, artist, is_misc, created


def add_to_homepage(slug, artist):
    path = os.path.join(CONTENT, 'index.txt')
    lines = read_lines(path)
    try:
        h = lines.index('## Artists')
    except ValueError:
        raise Refused('_content/index.txt has no "## Artists" section')
    group = []
    for i in range(h + 1, len(lines)):
        if not lines[i].strip() or lines[i].startswith('## ') or lines[i].strip() == '-':
            break
        group.append(i)
    if any(entry_target(lines[i]) == slug for i in group):
        return
    new_line = f'{artist} | {slug}'
    if group:
        insert_sorted(lines, group, new_line, artist)
    else:
        lines.insert(h + 1, new_line)
    write_lines(path, lines)


def add_update(text, keep=5):
    path = os.path.join(CONTENT, 'index.txt')
    lines = read_lines(path)
    try:
        h = lines.index('## Latest Updates')
    except ValueError:
        raise Refused('_content/index.txt has no "## Latest Updates" section')
    end = h + 1
    while end < len(lines) and not lines[end].startswith('## '):
        end += 1
    items = [l for l in lines[h + 1:end] if l.strip()]
    items = [text.strip()] + items
    lines[h + 1:end] = items[:keep] + ['']
    write_lines(path, lines)


def main(argv):
    p = argparse.ArgumentParser(
        prog='python _new.py',
        description='Start a new chord chart and list it on its artist page.')
    p.add_argument('artist_slug', help='e.g. billy-joel (the folder under chords/)')
    p.add_argument('album', help='album heading, e.g. "52nd Street" or "Miscellaneous"')
    p.add_argument('title', help='song title as shown on the page')
    p.add_argument('--year', help='year for the "From the album" line')
    p.add_argument('--artist', help='artist name for the chart header')
    p.add_argument('--update', metavar='TEXT',
                   help='add a line to the top of Latest Updates (keeps 5)')
    args = p.parse_args(argv)

    slug = args.artist_slug.strip()
    if slugify(slug) != slug:
        print(f'ERROR  artist slug should look like "{slugify(slug)}"', file=sys.stderr)
        return 2
    album, title = args.album.strip(), args.title.strip()
    if not album or not title or '|' in title:
        print('ERROR  album and title must be non-empty and the title cannot contain "|"',
              file=sys.stderr)
        return 2

    artist_dir = os.path.join(ROOT, 'chords', slug)
    try:
        # Work out the chart path first so nothing is written if it exists.
        content_path = os.path.join(CONTENT, slug + '.txt')
        before = read_lines(content_path) if os.path.exists(content_path) else None
        target, artist, is_misc, created = add_to_artist(slug, album, title, args.artist)
        chart = os.path.join(artist_dir, *target.split('/'))
        if os.path.exists(chart):
            if before is None:
                os.remove(content_path)
            else:
                write_lines(content_path, before)
            raise Refused(f'{os.path.relpath(chart, ROOT)} already exists')
        if created:
            add_to_homepage(slug, artist)
        if args.update:
            add_update(args.update)
    except Refused as e:
        print(f'ERROR  {e}', file=sys.stderr)
        return 2

    os.makedirs(os.path.dirname(chart), exist_ok=True)
    head = [f'{title.upper()} by {artist.upper()}']
    if not is_misc:
        head.append(f'From the album {album.upper()} ({args.year or "YEAR"})')
    with open(chart, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(head) + '\n\n')

    rel = os.path.relpath(chart, ROOT).replace(os.sep, '/')
    print(f'Created  {rel}')
    print(f'Listed   {title} | {target}  in _content/{slug}.txt')
    if created:
        print(f'New artist: created _content/{slug}.txt (edit its description) '
              'and added it to the homepage Artists list')
    if args.update:
        print('Added to Latest Updates')
    if not is_misc and not args.year:
        print(f'Reminder: replace YEAR in the header of {rel}')

    import _build
    return _build.main([])


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
