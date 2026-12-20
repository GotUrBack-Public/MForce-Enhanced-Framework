# Repository statistics performance

Run these commands at the repository root with Python 3 and Git.

```sh
python3 scripts/benchmark_repository_stats.py
python3 scripts/benchmark_repository_stats.py --files 1000 --lines 1000
```

The [benchmark](../scripts/benchmark_repository_stats.py) stages synthetic
Python files in a temporary repository, 100 files per directory. Each line
contains four letters and a newline. It checks all three counts on every
pass and discards the first measurement. Times cover the Git file listing
and counting in `calculate()`. They exclude setup, JSON output and publishing.

## Sample run

Debian 13 on x86-64, Python 3.12.16, Git 2.56.1, five timed runs per row.

| Files | Nonblank lines per file | Median | Range |
| ---: | ---: | ---: | ---: |
| 1,000 | 20 | 24 ms | 24–39 ms |
| 10,000 | 20 | 256 ms | 235–270 ms |
| 1,000 | 1,000 | 141 ms | 128–157 ms |

Increasing either file count or source size increased elapsed time here.
The generator holds the tracked path list and distinct parent directories
in memory, then reads source files line by line. The longest line can
affect peak memory. The sample uses a warm local filesystem and shallow
paths. Repeat it on the same host before comparing changes. These figures
do not predict cold starts, mobile storage or total CI time.
