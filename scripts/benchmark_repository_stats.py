"""Measure calculate() on synthetic tracked files, without touching the checkout."""
import argparse
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from repository_stats import calculate


def measure(files, lines, repeats):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        subprocess.run(["git", "init", "-q", tmp], check=True)
        content = b"pass\n" * lines
        for index in range(files):
            folder = root / f"group-{index // 100}"
            folder.mkdir(exist_ok=True)
            (folder / f"item-{index}.py").write_bytes(content)
        subprocess.run(["git", "-C", tmp, "add", "-f", "."], check=True)
        expected = {"files": files, "directories": (files + 99) // 100,
                    "code_lines": files * lines}
        samples = []
        for _ in range(repeats + 1):
            start = time.perf_counter()
            counts = calculate(root)
            elapsed = time.perf_counter() - start
            if counts != expected:
                raise RuntimeError(f"expected {expected}, got {counts}")
            samples.append(elapsed)
    return samples[1:]  # Discard one warm-up pass.


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--files", type=int, nargs="+", default=[1000, 10000])
    cli.add_argument("--lines", type=int, default=20)
    cli.add_argument("--repeats", type=int, default=5)
    args = cli.parse_args()
    if min(*args.files, args.lines, args.repeats) < 1:
        cli.error("files, lines and repeats must all be positive")
    for size in args.files:
        times = measure(size, args.lines, args.repeats)
        print(f"{size} files, {args.lines} lines each, {len(times)} samples: "
              f"median {statistics.median(times):.3f}s "
              f"(range {min(times):.3f}–{max(times):.3f}s)")
