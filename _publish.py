"""Check the site, then commit and push everything you changed.

    python _publish.py                  commit message written for you,
                                        e.g. "Add Honesty by Billy Joel"
    python _publish.py "My message"     use your own commit message

Steps:
  1. builds the pages (so your local preview is current) and stops if the
     build reports a BROKEN link or a content error
  2. stops if a new or changed chart still has the YEAR placeholder in its
     header, or if a new chart has nothing below its header
  3. shows what it is about to commit, with the message, and asks y/n
  4. on "y": git add -A, git commit, git push

Pushing to main starts the GitHub Actions workflow, which builds the site
and deploys it to musichords.org.
"""

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, '_content')


class Stop(Exception):
    pass


def git(*args, check=True):
    result = subprocess.run(['git', *args], cwd=ROOT, capture_output=True,
                            text=True, encoding='utf-8')
    if check and result.returncode != 0:
        raise Stop(f'git {" ".join(args)} failed:\n{result.stderr.strip()}')
    return result.stdout


def changed_files():
    """[(kind, path)] for every change git would commit with add -A.
    kind is one of: new, changed, deleted, renamed."""
    out = git('status', '--porcelain=v1', '-z', '--untracked-files=all')
    parts = out.split('\0')
    changes = []
    i = 0
    while i < len(parts) and parts[i]:
        code, path = parts[i][:2], parts[i][3:]
        i += 1
        if 'R' in code:
            changes.append(('renamed', path))
            i += 1  # the old name follows a rename
        elif code == '??' or 'A' in code:
            changes.append(('new', path))
        elif 'D' in code:
            changes.append(('deleted', path))
        else:
            changes.append(('changed', path))
    return changes


def is_chart(path):
    return path.startswith('chords/') and path.endswith('.txt')


# ---------------------------------------------------------------- checks

def chart_problems(changes):
    problems = []
    for kind, path in changes:
        if not is_chart(path) or kind == 'deleted':
            continue
        with open(os.path.join(ROOT, *path.split('/')), encoding='utf-8',
                  errors='replace') as f:
            lines = f.read().splitlines()
        if any(re.search(r'\(YEAR\)', line) for line in lines[:3]):
            problems.append(f'{path}: replace the YEAR placeholder in the header')
        if kind in ('new', 'renamed'):
            blank = next((i for i, l in enumerate(lines) if not l.strip()), None)
            body = lines[blank + 1:] if blank is not None else lines[2:]
            if not any(l.strip() for l in body):
                problems.append(f'{path}: nothing below the header yet')
    return problems


# ---------------------------------------------------------------- message

def chart_labels():
    """{chart path: "Honesty by Billy Joel"} from the _content files."""
    labels = {}
    for name in sorted(os.listdir(CONTENT)):
        if not name.endswith('.txt') or name == 'index.txt':
            continue
        slug = name[:-4]
        artist = slug
        flat = True
        with open(os.path.join(CONTENT, name), encoding='utf-8-sig') as f:
            lines = f.read().splitlines()
        for line in lines:
            if line.startswith('title:') and artist == slug:
                artist = line.partition(':')[2].strip()
            if line.startswith('## '):
                flat = False
        for line in lines:
            text, sep, target = line.rpartition(' | ')
            if not sep or line.startswith('## '):
                continue
            text = re.sub(r'<[^>]+>', '', text).strip()
            if flat and ' - ' in text:
                who, _, song = text.partition(' - ')
                label = (song, who)
            else:
                label = (text, artist)
            labels[f'chords/{slug}/{target.strip()}'] = label
    return labels


def describe(items):
    """[(song, artist)] -> "Honesty and Zanzibar by Billy Joel"."""
    artists = {a for _, a in items}
    if len(items) == 1:
        return f'{items[0][0]} by {items[0][1]}'
    if len(artists) == 1 and len(items) <= 3:
        songs = [s for s, _ in items]
        return f'{", ".join(songs[:-1])} and {songs[-1]} by {items[0][1]}'
    if len(items) == 2:
        return ' and '.join(f'{s} by {a}' for s, a in items)
    if len(artists) == 1:
        return f'{len(items)} charts by {items[0][1]}'
    return f'{len(items)} charts'


def auto_message(changes):
    labels = chart_labels()

    def label(path):
        if path in labels:
            return labels[path]
        return (os.path.basename(path)[:-4].replace('-', ' ').title(),
                path.split('/')[1].replace('-', ' ').title())

    groups = {'new': [], 'changed': [], 'deleted': []}
    for kind, path in changes:
        if is_chart(path):
            groups['deleted' if kind == 'deleted' else
                   'new' if kind in ('new', 'renamed') else 'changed'].append(label(path))
    parts = []
    for kind, verb in (('new', 'add'), ('changed', 'update'), ('deleted', 'remove')):
        if groups[kind]:
            parts.append(f'{verb} {describe(groups[kind])}')
    if parts:
        message = '; '.join(parts)
        return message[0].upper() + message[1:]

    paths = [p for _, p in changes]
    if paths == ['_content/index.txt']:
        return 'Update homepage'
    pages = [p for p in paths if p.startswith('_content/') and p != '_content/index.txt']
    if pages and len(pages) == len(paths):
        names = [chart_artist(p) for p in pages]
        if len(names) == 1:
            return f'Update {names[0]} page'
        if len(names) == 2:
            return f'Update {names[0]} and {names[1]} pages'
        return f'Update {len(names)} artist pages'
    if len(paths) <= 3:
        return 'Update ' + ', '.join(os.path.basename(p) for p in paths)
    return f'Update {len(paths)} files'


def chart_artist(content_path):
    with open(os.path.join(ROOT, *content_path.split('/')), encoding='utf-8-sig') as f:
        for line in f:
            if line.startswith('title:'):
                return line.partition(':')[2].strip()
    return os.path.basename(content_path)[:-4]


# ---------------------------------------------------------------- main

def main(argv):
    sys.stdout.reconfigure(line_buffering=True)
    if len(argv) > 1 or (argv and argv[0] in ('-h', '--help')):
        print(__doc__)
        return 0 if argv and argv[0] in ('-h', '--help') else 2
    message = argv[0].strip() if argv else None

    try:
        branch = git('rev-parse', '--abbrev-ref', 'HEAD').strip()
        if branch != 'main':
            raise Stop(f'you are on branch "{branch}"; switch to main first')

        sys.dont_write_bytecode = True
        sys.path.insert(0, ROOT)
        import _build
        print('Building...')
        status = _build.main([])
        if status != 0:
            raise Stop('the build reported problems (above). Nothing was committed.')

        changes = changed_files()
        if not changes:
            print('Nothing to publish: no changes since the last commit.')
            return 0

        problems = chart_problems(changes)
        if problems:
            raise Stop('these charts are not ready. Nothing was committed.\n  '
                       + '\n  '.join(problems))

        message = message or auto_message(changes)
    except Stop as e:
        print(f'\nSTOPPED: {e}', file=sys.stderr)
        return 1

    print('\nAbout to commit and push to main:\n')
    width = max(len(k) for k, _ in changes)
    for kind, path in changes:
        print(f'  {kind:<{width}}  {path}')
    print(f'\nCommit message: {message}\n')
    try:
        answer = input('Commit and push? [y/N] ').strip().lower()
    except EOFError:
        answer = ''
    if answer not in ('y', 'yes'):
        print('Nothing committed.')
        return 1

    try:
        git('add', '-A')
        git('commit', '-q', '-m', message)
        commit = git('log', '-1', '--format=%h').strip()
        print(f'Committed {commit}. Pushing...')
    except Stop as e:
        print(f'\nSTOPPED: {e}', file=sys.stderr)
        return 1

    push = subprocess.run(['git', 'push', 'origin', 'main'], cwd=ROOT)
    if push.returncode != 0:
        print('\nThe commit was made but the push failed. If GitHub has commits you '
              'do not have yet, run "git pull --rebase", then "git push".', file=sys.stderr)
        return 1
    print('\nPushed. GitHub Actions is now building and deploying the site '
          '(about a minute).')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
