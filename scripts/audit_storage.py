"""Inspect local media and history without importing Flask or connecting to providers."""

import argparse
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
KINDS = ("uploads", "generated", "processed")
MIB = 1024**2


@dataclass
class MediaFile:
    path: Path
    size: int
    linked: bool
    group: int = 0
    linked_twin: bool = False


def references(database):
    """Track app-generated fields only, never treat a prompt as a file reference."""
    keys = set()
    originals = set()
    related = set()
    warnings = Counter()
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "standalone_media" in tables:
            keys.update(conn.execute("SELECT folder,filename FROM standalone_media"))
        cloud_ids = set()
        if "cloud_assets" in tables:
            cloud_ids = {row[0] for row in conn.execute("SELECT image_id FROM cloud_assets")}
        for row_id, name, raw in conn.execute("SELECT id,filename,predictions FROM upload_history"):
            try:
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError
            except (ValueError, TypeError):
                warnings["Unreadable history records"] += 1
                data = {}
            if name.startswith(("https://", "http://")):
                warnings["Older cloud links without local filenames"] += 1
            else:
                if row_id in cloud_ids:
                    warnings["History entries with cloud copies"] += 1
                source = data.get("source")
                folder = (
                    "generated" if isinstance(source, str) and "generation" in source else "uploads"
                )
                originals.add((folder, name))
                if not isinstance(source, str) or not source:
                    # Preserve possible matches when older records lack a media type.
                    keys.update((kind, name) for kind in ("uploads", "generated"))
                    warnings["Records checked in both folders due to missing source"] += 1
                else:
                    keys.add((folder, name))
            for url in media_urls(data):
                if not url:
                    continue
                if not isinstance(url, str) or not url.startswith("/") or url.count("/") != 2:
                    warnings["Unrecognized image references"] += 1
                    continue
                _, kind, filename = url.split("/")
                if kind in KINDS and filename:
                    related.add((kind, filename))
                else:
                    warnings["Unrecognized image references"] += 1
    return keys | related, originals, related, warnings


def media_urls(data):
    yield data.get("init_image_url")
    ocr = data.get("ocr")
    if isinstance(ocr, dict):
        yield ocr.get("annotated_image_url")
    yolo = data.get("yolo")
    if isinstance(yolo, dict):
        for result in yolo.values():
            if isinstance(result, dict):
                for field in ("mask_url", "plot_url", "processed_image_url"):
                    yield result.get(field)


def scan(root):
    root = root.resolve()
    keys, originals, related, notes = references(root / "analysis_history.db")
    files = []
    by_size = defaultdict(list)
    for parent in (root / "instance" / "media", root / "static"):
        for kind in KINDS:
            folder = parent / kind
            if not folder.exists():
                continue
            if folder.resolve() != folder.absolute():
                notes["Skipped linked folders"] += 1
                continue
            for path in sorted(folder.iterdir()):
                if path.name.startswith("."):
                    continue
                if path.is_symlink() or not path.is_file():
                    notes["Skipped links or nested folders"] += 1
                    continue
                stat = path.stat()
                item = MediaFile(path.relative_to(root), stat.st_size, (kind, path.name) in keys)
                files.append(item)
                if stat.st_nlink == 1:
                    by_size[item.size].append(item)
                else:
                    notes["Hard-linked files excluded from duplicate estimates"] += 1

    present = {(i.path.parent.name, i.path.name) for i in files}
    for label, refs in (
        ("Main image paths absent locally", originals),
        ("Reference or processed paths absent locally", related),
    ):
        if refs - present:
            notes[label] = len(refs - present)
    groups = []
    for _, items in sorted(by_size.items(), reverse=True):
        if len(items) < 2:
            continue
        matches = defaultdict(list)
        for item in items:
            with (root / item.path).open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").digest()
            matches[digest].append(item)
        for group in matches.values():
            if len(group) > 1:
                groups.append(group)
                has_link = any(i.linked for i in group)
                for item in group:
                    item.group = len(groups)
                    item.linked_twin = not item.linked and has_link
    return files, groups, notes


def total(items):
    return sum(item.size for item in items)


def summary(files, groups):
    unlinked = [item for item in files if not item.linked]
    return [
        ("Local files", len(files), total(files)),
        (
            "Extra copies",
            sum(len(g) - 1 for g in groups),
            sum((len(g) - 1) * g[0].size for g in groups),
        ),
        ("No app reference", len(unlinked), total(unlinked)),
        (
            "Unlinked with a linked twin",
            sum(i.linked_twin for i in files),
            total(i for i in files if i.linked_twin),
        ),
    ]


def report(files, groups, notes):
    cards = "".join(
        f"<section>{label}<strong>{count:,}</strong>{size / MIB:,.2f} MiB</section>"
        for label, count, size in summary(files, groups)
    )
    rows = []
    for item in sorted(files, key=lambda i: (not i.linked_twin, i.group or float("inf"), -i.size)):
        status = "Linked" if item.linked else "No reference"
        if item.linked_twin:
            status = "Linked twin available"
        rows.append(
            f'<tr data-linked="{int(item.linked)}" data-group="{item.group}" data-twin="{int(item.linked_twin)}">'
            f"<td>{escape(item.path.as_posix())}</td><td>{status}</td>"
            f"<td>{item.group or '—'}</td><td>{item.size / 1024:,.1f}</td></tr>"
        )
    folders = []
    for kind in KINDS:
        items = [item for item in files if item.path.parent.name == kind]
        folders.append(f"{kind.title()} {total(items) / MIB:,.2f} MiB")
    template = Template(Path(__file__).with_name("storage_report.html").read_text(encoding="utf-8"))
    return template.substitute(
        cards=cards,
        rows="".join(rows),
        folders=" · ".join(folders),
        groups=len(groups),
        date=datetime.now().strftime("%d %b %Y, %H:%M"),
        notes="".join(f"<li>{label} ({n})</li>" for label, n in notes.items()),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report", action="store_true", help="Save a private HTML inventory under instance/"
    )
    args = parser.parse_args()
    try:
        files, groups, notes = scan(ROOT)
        for label, count, size in summary(files, groups):
            print(f"{label:<34} {count:>6}   {size / MIB:>9.2f} MiB")
        print(f"Matching groups: {len(groups)}. Categories overlap. Review before cleanup.")
        for key, n in notes.items():
            print(f"{key}: {n}")
        if args.report:
            output = ROOT / "instance" / "storage-audit.html"
            output.parent.mkdir(exist_ok=True)
            if output.resolve() != output or (output.exists() and output.stat().st_nlink != 1):
                parser.error("Refusing to overwrite a linked report.")
            output.write_text(report(files, groups, notes), encoding="utf-8")
            print("Report saved to instance/storage-audit.html. Keep filenames private.")
    except (OSError, sqlite3.Error) as exc:
        parser.error(
            f"Storage scan incomplete. Check the history database and media folders. {exc}"
        )


if __name__ == "__main__":
    main()
