#!/usr/bin/env python3
"""Poll a folder, process stable files, and move successful files to an archive.

Usage:
    python folder_watcher.py ./incoming ./archive --interval 2

Files are treated as text encoded with UTF-8. Replace ``process_contents`` with
application-specific processing logic. This script uses only the Python standard
library.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import time
from pathlib import Path
from typing import NamedTuple


LOGGER = logging.getLogger("folder_watcher")


class FileState(NamedTuple):
    size: int
    modified_ns: int


def process_contents(contents: str, source: Path) -> None:
    """Process a file's text; replace this example with your own logic."""
    line_count = len(contents.splitlines())
    LOGGER.info(
        "Processed %s (%d characters, %d lines)",
        source.name,
        len(contents),
        line_count,
    )


def archive_path(source: Path, archive_dir: Path) -> Path:
    """Choose an archive filename that does not overwrite an existing file."""
    destination = archive_dir / source.name
    if not destination.exists():
        return destination

    timestamp = time.strftime("%Y%m%d-%H%M%S")
    candidate = archive_dir / f"{source.stem}-{timestamp}{source.suffix}"
    counter = 1
    while candidate.exists():
        candidate = archive_dir / f"{source.stem}-{timestamp}-{counter}{source.suffix}"
        counter += 1
    return candidate


def process_file(source: Path, archive_dir: Path) -> None:
    """Read and process a file, then archive it only after successful processing."""
    try:
        initial_stat = source.stat()
        initial_state = FileState(initial_stat.st_size, initial_stat.st_mtime_ns)
        contents = source.read_text(encoding="utf-8")
        current_stat = source.stat()
        if FileState(current_stat.st_size, current_stat.st_mtime_ns) != initial_state:
            LOGGER.info("Skipping %s because it changed while being read", source.name)
            return

        process_contents(contents, source)
        destination = archive_path(source, archive_dir)
        shutil.move(str(source), str(destination))
        LOGGER.info("Archived %s as %s", source.name, destination.name)
    except (OSError, UnicodeError) as exc:
        LOGGER.exception("Could not process %s: %s", source, exc)
    except Exception:
        # Keep the watcher alive if application-specific processing fails.
        LOGGER.exception("Processing failed for %s; leaving it in place", source)


def watch_folder(watch_dir: Path, archive_dir: Path, interval: float) -> None:
    """Poll for files that have the same size and modification time twice."""
    watch_dir.mkdir(parents=True, exist_ok=True)
    archive_dir.mkdir(parents=True, exist_ok=True)

    watch_resolved = watch_dir.resolve()
    archive_resolved = archive_dir.resolve()
    if watch_resolved == archive_resolved or watch_resolved in archive_resolved.parents:
        raise ValueError("The archive directory must not be the watched directory or inside it")

    LOGGER.info("Watching %s; archiving successful files to %s", watch_dir, archive_dir)
    observed: dict[Path, FileState] = {}

    while True:
        seen: set[Path] = set()
        try:
            for path in watch_dir.iterdir():
                if path.is_symlink() or not path.is_file():
                    continue

                seen.add(path)
                try:
                    stat = path.stat()
                    state = FileState(stat.st_size, stat.st_mtime_ns)
                    if observed.get(path) == state:
                        process_file(path, archive_dir)
                        observed.pop(path, None)
                    else:
                        observed[path] = state
                except OSError:
                    LOGGER.exception("Could not inspect %s", path)
        except OSError:
            LOGGER.exception("Could not read watched directory %s", watch_dir)

        # Forget removed files so a later file with the same name is detected.
        observed = {path: state for path, state in observed.items() if path in seen}
        time.sleep(interval)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watch_dir", type=Path, help="directory to monitor")
    parser.add_argument("archive_dir", type=Path, help="directory for successfully processed files")
    parser.add_argument("--interval", type=float, default=2.0, help="poll interval in seconds (default: 2)")
    args = parser.parse_args()

    if args.interval <= 0:
        parser.error("--interval must be greater than zero")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        watch_folder(args.watch_dir, args.archive_dir, args.interval)
    except KeyboardInterrupt:
        LOGGER.info("Stopped by user")
    except (OSError, ValueError) as exc:
        LOGGER.error("Watcher could not start: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
