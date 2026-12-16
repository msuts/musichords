"""Start a new chord chart, list it on the site, and open it in your editor.

Album pages:
    python _new.py <artist-slug> "<Album>" "<Song Title>" [options]
Christmas and One-Offs (single lists, no albums):
    python _new.py christmas "<Artist>" "<Song Title>" [options]
    python _new.py one-offs "<Artist>" "<Song Title>" [options]

    --year 1977        year for the "From the album" line (default: a YEAR
                       placeholder, which _publish.py won't let you publish)
    --album "Name"     Christmas/One-Offs only: add a "From the album" line
    --artist "Name"    album pages: artist name for the chart header and,
                       for a new artist, the page title (default: the title
                       in _content/<artist-slug>.txt, or the slug in title
                       case for a new artist)
    --update "text"    add a line to the top of Latest Updates on the
                       homepage, keeping the newest 5
    --no-open          don't open the new chart in your editor

Example:

    python _new.py billy-joel "52nd Street" "Honesty" --year 1978

  1. creates chords/billy-joel/52nd-street/honesty.txt containing
         HONESTY by BILLY JOEL
         From the album 52ND STREET (1978)
  2. adds "Honesty | 52nd-street/honesty.txt" under "## 52nd Street" in
     _content/billy-joel.txt (in alphabetical position if that album's list
     is already alphabetical, otherwise at the end)
  3. rebuilds the pages with _build.py, so you can preview them
  4. opens the chart in your default editor for .txt files

Album pages: an album not on the page yet gets a new "## Album" heading,
placed before "## Miscellaneous" if there is one. The album is matched by
its heading or its folder name, ignoring a leading "The", so "The Sound of
the Life of the Mind" finds "Sound of the Life". If a heading is a short
form of a different folder name (the Beach Boys' "Today"), type the heading
as it appears. Miscellaneous uses the misc/ folder and the chart gets no
"From the album" line. A new artist gets a _content file (with a
description to edit later) and a line in the homepage Artists list.

Christmas and One-Offs: the line "Artist - Title | file.txt" goes in
alphabetical order. The file is named the way that list already names its
files: by title on Christmas (im-not-ready-for-christmas.txt), artist then
title on One-Offs (adele-cant-let-go.txt).
"""

import argparse
import os
import re
import subprocess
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


def bare(slug_text):
    return slug_text[4:] if slug_text.startswith('the-') else slug_text


def plan_album_entry(slug, lines, album, title, artist, year):
    """Add the song line under its album heading in `lines` (an album page).
    Returns (chart path relative to chords/<slug>/, chart header lines)."""
    is_misc = album.casefold() in MISC
    start = body_start(lines)
    found = sections(lines, start)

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
    refuse_if_listed(slug, lines, start, target)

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

    header = [f'{title.upper()} by {artist.upper()}']
    if not is_misc:
        header.append(f'From the album {album.upper()} ({year or "YEAR"})')
    return target, header


def plan_flat_entry(slug, lines, artist, title, album, year):
    """Add "Artist - Title | file" to a single-list page (Christmas,
    One-Offs). Returns (chart path relative to chords/<slug>/, header)."""
    start = body_start(lines)
    entries = [i for i in range(start, len(lines)) if lines[i].strip()]

    # Name the file the way this list already does: with the artist in front
    # (one-offs: adele-cant-let-go.txt) or by title only (christmas).
    with_artist = 0
    for i in entries:
        text, _, target = lines[i].rpartition(' | ')
        stem = os.path.basename(target.strip())[:-4]
        if stem.startswith(bare(slugify(text.split(' - ')[0])) + '-'):
            with_artist += 1
    stem = slugify(title)
    if with_artist * 2 > len(entries):
        stem = f'{bare(slugify(artist))}-{stem}'
    target = f'{stem}.txt'
    refuse_if_listed(slug, lines, start, target)

    text = f'{artist} - {title}'
    if entries:
        insert_sorted(lines, entries, f'{text} | {target}', text)
    else:
        lines.append(f'{text} | {target}')

    header = [f'{title.upper()} by {artist.upper()}']
    if album:
        header.append(f'From the album {album.upper()} ({year or "YEAR"})')
    return target, header


def refuse_if_listed(slug, lines, start, target):
    for line in lines[start:]:
        if line.strip() and not line.startswith('## ') and entry_target(line) == target:
            raise Refused(f'_content/{slug}.txt already lists {target}')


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


def open_in_editor(path):
    try:
        if hasattr(os, 'startfile'):
            os.startfile(path)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', path])
        else:
            subprocess.Popen(['xdg-open', path])
    except OSError as e:
        print(f'Could not open an editor ({e}); open the chart yourself.')


def main(argv):
    p = argparse.ArgumentParser(
        prog='python _new.py',
        description='Start a new chord chart and list it on the site.')
    p.add_argument('artist_slug', help='e.g. billy-joel, christmas, one-offs')
    p.add_argument('album', metavar='album_or_artist',
                   help='album heading, e.g. "52nd Street"; for christmas and '
                        'one-offs, the artist')
    p.add_argument('title', help='song title as shown on the page')
    p.add_argument('--year', help='year for the "From the album" line')
    p.add_argument('--album', dest='flat_album', metavar='NAME',
                   help='christmas/one-offs only: album for the chart header')
    p.add_argument('--artist', help='album pages: artist name for the chart header')
    p.add_argument('--update', metavar='TEXT',
                   help='add a line to the top of Latest Updates (keeps 5)')
    p.add_argument('--no-open', action='store_true',
                   help="don't open the new chart in your editor")
    args = p.parse_args(argv)

    slug = args.artist_slug.strip()
    if slugify(slug) != slug:
        print(f'ERROR  artist slug should look like "{slugify(slug)}"', file=sys.stderr)
        return 2
    second, title = args.album.strip(), args.title.strip()
    if not second or not title or '|' in title + second:
        print('ERROR  the album/artist and title must be non-empty and cannot contain "|"',
              file=sys.stderr)
        return 2

    content_path = os.path.join(CONTENT, slug + '.txt')
    created = not os.path.exists(content_path)
    try:
        if created:
            artist = args.artist or ' '.join(w.capitalize() for w in slug.split('-'))
            lines = [f'title: {artist}',
                     f'description: Explore chord charts for songs by {artist}, '
                     f"including tracks from '{second}'.",
                     '']
        else:
            lines = read_lines(content_path)
        start = body_start(lines)
        flat = (not created and not sections(lines, start)
                and any(l.strip() for l in lines[start:]))

        if flat:
            if args.artist:
                raise Refused(f'{slug} is a single list: give the artist as the '
                              'second argument, not --artist')
            target, header = plan_flat_entry(slug, lines, second, title,
                                             args.flat_album, args.year)
        else:
            if args.flat_album:
                raise Refused('--album is only for Christmas and One-Offs; '
                              'the album is the second argument here')
            if not created:
                artist = args.artist or header_value(lines, 'title')
            target, header = plan_album_entry(slug, lines, second, title,
                                              artist, args.year)

        chart = os.path.join(ROOT, 'chords', slug, *target.split('/'))
        if os.path.exists(chart):
            raise Refused(f'{rel(chart)} already exists')

        # Everything checked: now write.
        write_lines(content_path, lines)
        if created:
            add_to_homepage(slug, artist)
        if args.update:
            add_update(args.update)
    except Refused as e:
        print(f'ERROR  {e}', file=sys.stderr)
        return 2

    os.makedirs(os.path.dirname(chart), exist_ok=True)
    with open(chart, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(header) + '\n\n')

    entry = next(l for l in lines if entry_target(l) == target and ' | ' in l)
    print(f'Created  {rel(chart)}')
    print(f'Listed   {entry}  in _content/{slug}.txt')
    if created:
        print(f'New artist: created _content/{slug}.txt (edit its description) '
              'and added it to the homepage Artists list')
    if args.update:
        print('Added to Latest Updates')
    if any('(YEAR)' in h for h in header):
        print(f'Reminder: replace YEAR in the header of {rel(chart)}')

    sys.dont_write_bytecode = True
    import _build
    status = _build.main([])
    if not args.no_open:
        open_in_editor(chart)
    return status


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
