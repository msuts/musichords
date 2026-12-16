# MusiChords

Source for [musichords.org](https://musichords.org). Chord charts are plain
`.txt` files in `chords/`; the HTML pages are generated from `_content/` by
`_build.py` and are not committed.

## Workflow

Add a song:

```
python _new.py billy-joel "52nd Street" "Honesty" --year 1978
python _new.py one-offs "Adele" "Hello"
```

This creates the chart, lists it on the page, and opens it in your editor.
Add `--update "text"` to post it under Latest Updates. Write the chords,
then:

```
python _publish.py
```

It checks for broken links, a leftover `YEAR` or an empty chart, shows what
it will commit, and pushes after you answer `y`. GitHub Actions then builds
and deploys the site (about a minute).

To change titles, order or descriptions, edit `_content/` and run
`python _publish.py`. To preview locally, run `python _build.py` and open
`index.html`. Never edit the `.html` files: they are regenerated.

Options for each script: `python _new.py --help`, and the notes at the top
of `_build.py` and `_publish.py`.
