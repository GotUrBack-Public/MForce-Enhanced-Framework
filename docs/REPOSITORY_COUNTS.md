# Where the file and folder counts come from

The [badge generator](../scripts/repository_stats.py) reads the Git index
and checks files in the working tree. The [local metrics helper](../src/mforce/metrics/counts.py)
uses the same file and folder rules in a valid checkout.

| Input | Effect on counts |
| --- | --- |
| Tracked regular file or symlink present on disk | One file |
| Removed file still in the index | Skipped along with any now-unused parent folders |
| Two files under `a/b/` | Two files and two distinct directories, `a` and `a/b` |
| Root-level file or empty directory | No additional directory |
| Untracked file in a Git checkout | Skipped |

Only the badge generator counts source lines. It reads the current contents
of tracked files, including unstaged edits. Each nonblank line counts,
including comments and tests. Extensions are matched case-insensitively
against `CODE_SUFFIXES`. Symlinks add no source lines.

## Try a small example

Stage `README.md`, `a/b/app.py` containing a comment, a blank line and
`pass`, and an empty `a/b/style.css`. Leave `notes.txt` untracked.
The badge counts are **3 files, 2 directories and 2 code lines**.

The local helper also reports the source, goals, remaining counts and
progress capped at 100%. Without a usable Git index at the requested root,
it falls back to walking the filesystem. That can include `notes.txt`.
The walk skips `.git`, `__pycache__`, `.venv`, `venv`, `node_modules` and
`.tox`. The badge generator requires Git and has no archive fallback.
