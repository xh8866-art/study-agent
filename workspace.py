"""Notes for the web app: accept uploads safely and build a searchable index.

Uploaded files are untrusted input. Only the file's base name is used, only the
supported extensions are kept, and there are caps on count and size. Everything
lives in a temporary folder that the caller deletes.
"""
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from chunker import Chunk, chunk_sections, group_units
from guard import scan
from index import build_index
from loader import LOADERS, MIN_WORDS, SUPPORTED, Skipped, load_folder

MAX_FILES = 20
MAX_FILE_BYTES = 50_000_000     # a 100-200 slide deck with pictures is often 10-50 MB
MAX_TOTAL_BYTES = 200_000_000
MB = 1_000_000


@dataclass
class Workspace:
    chunks: list[Chunk]                                  # what search and citations use: one per section or slide
    db_path: Path
    folder: Path
    units: list[Chunk] = field(default_factory=list)     # what the study guide and quiz use: slides grouped together
    sources: list[str] = field(default_factory=list)
    not_used: list[Skipped] = field(default_factory=list)  # sections left out of the notes, with reasons
    flagged: list[dict] = field(default_factory=list)   # chunks the injection scanner would quarantine
    skipped: list[str] = field(default_factory=list)    # uploads that were not used, with the reason
    _tmp: tempfile.TemporaryDirectory | None = None

    def close(self) -> None:
        if self._tmp:
            self._tmp.cleanup()
            self._tmp = None


def build_workspace(folder: str | Path, skipped: list[str] | None = None,
                    _tmp: tempfile.TemporaryDirectory | None = None) -> Workspace:
    """Load, chunk and index every supported file in `folder`."""
    folder = Path(folder)
    not_used: list[Skipped] = []
    chunks = chunk_sections(load_folder(folder, skipped=not_used))
    holder = _tmp or tempfile.TemporaryDirectory(prefix="study-agent-")
    db_path = Path(holder.name) / "notes.db"
    build_index(chunks, db_path)
    flagged = [{"citation": f"{c.source} > {c.location}", "reasons": r}
               for c in chunks if (r := scan(c.text))]
    return Workspace(chunks=chunks, db_path=db_path, folder=folder, units=group_units(chunks),
                     not_used=not_used, sources=sorted({c.source for c in chunks}), flagged=flagged,
                     skipped=skipped or [], _tmp=holder)


def workspace_from_uploads(files: list[tuple[str, bytes]]) -> Workspace:
    """`files` is [(filename, bytes)], as an upload widget provides them."""
    holder = tempfile.TemporaryDirectory(prefix="study-agent-")
    notes = Path(holder.name) / "notes"
    notes.mkdir()
    skipped, used, total = [], set(), 0
    for name, data in files:
        base = Path(name.replace("\\", "/")).name   # drop any directory part
        suffix = Path(base).suffix.lower()
        if len(used) >= MAX_FILES:
            skipped.append(f"{base}: more than {MAX_FILES} files")
        elif suffix == ".ppt":
            skipped.append(f"{base}: the old .ppt format is not supported; in PowerPoint use Save As and pick .pptx or PDF")
        elif suffix not in SUPPORTED:
            skipped.append(f"{base}: unsupported type (use {', '.join(sorted(SUPPORTED))})")
        elif len(data) > MAX_FILE_BYTES:
            skipped.append(f"{base}: over {MAX_FILE_BYTES // MB} MB")
        elif total + len(data) > MAX_TOTAL_BYTES:
            skipped.append(f"{base}: would take the upload past {MAX_TOTAL_BYTES // MB} MB in total")
        elif not base or base.startswith(".") or base in used:
            skipped.append(f"{base or name}: unusable or duplicate file name")
        else:
            path = notes / base
            path.write_bytes(data)
            try:
                LOADERS[suffix](path)   # a corrupt file must not break the others
            except Exception as err:  # noqa: BLE001 - any parser error means "unreadable"
                path.unlink()
                skipped.append(f"{base}: could not be read ({type(err).__name__})")
                continue
            used.add(base)
            total += len(data)
    return build_workspace(notes, skipped, holder)


# --- command-line options shared by agent.py, quiz.py and study_guide.py -----------------

SAMPLE_FOLDER = "sample_notes"


@dataclass
class CliArgs:
    notes: str
    out: str | None
    rest: list[str]

    @property
    def is_sample(self) -> bool:
        return Path(self.notes).resolve() == Path(SAMPLE_FOLDER).resolve()


def parse_cli(argv: list[str]) -> CliArgs:
    """Pull `--notes FOLDER` and `--out FILE` out of argv; everything else is returned in `rest`.

    Exits with a plain message (no traceback) on a missing value or a missing folder.
    """
    args, values = list(argv), {"--notes": SAMPLE_FOLDER, "--out": None}
    for flag in values:
        if flag in args:
            i = args.index(flag)
            if i + 1 >= len(args) or args[i + 1].startswith("--"):
                raise SystemExit(f"{flag} needs a value, for example: {flag} my_notes" if flag == "--notes"
                                 else f"{flag} needs a file name, for example: {flag} guide.md")
            values[flag] = args[i + 1]
            del args[i:i + 2]
    if not Path(values["--notes"]).is_dir():
        raise SystemExit(f"Notes folder not found: {values['--notes']}")
    return CliArgs(notes=values["--notes"], out=values["--out"], rest=args)


def output_target(cli: CliArgs, sample_default: str) -> str | None:
    """Where to write results: the sample files for the sample notes, otherwise only where the
    user asked (--out), else None meaning "print". That keeps private notes out of tracked files."""
    return cli.out or (sample_default if cli.is_sample else None)


def group_not_used(items: list[Skipped]) -> list[tuple[str, str, list[str]]]:
    """[(file, reason, [locations])], so 40 image-only slides read as one line, not forty."""
    groups: dict[tuple[str, str], list[str]] = {}
    for it in items:
        reason = f"under {MIN_WORDS} words of text" if it.reason.startswith("only ") else it.reason
        groups.setdefault((it.source, reason), []).append(it.location)
    return [(src, reason, locs) for (src, reason), locs in groups.items()]


def not_used_lines(items: list[Skipped], show: int = 8) -> list[str]:
    """One plain line per (file, reason), listing up to `show` locations."""
    lines = []
    for src, reason, locs in group_not_used(items):
        where = ", ".join(l.split(":")[0] for l in locs[:show]) + (f" and {len(locs) - show} more" if len(locs) > show else "")
        lines.append(f"{src}: {len(locs)} not used ({reason}): {where}" if locs != ["(file)"]
                     else f"{src}: not used ({reason})")
    return lines
