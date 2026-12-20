"""Optional ATIF v2 event-log consolidation through the official ATIF SDK."""

from __future__ import annotations

from pathlib import Path

from .errors import InputError
from .otel import MAX_INPUT_BYTES, Trace


def _install_message() -> str:
    return (
        "reading ATIF event logs requires the optional dependency; "
        "install it with `pip install 'tracebench[atif]'`"
    )


def load_atif_events(path: str | Path) -> list[Trace]:
    """Consolidate an ATIF v2 event log, then read its trajectories with TraceBench."""
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file():
            raise InputError("ATIF event input must be a regular file, not a symlink")
        size = source.stat().st_size
    except OSError as exc:
        raise InputError(f"cannot read ATIF event file: {source}") from exc
    if size > MAX_INPUT_BYTES:
        raise InputError(f"ATIF file exceeds the {MAX_INPUT_BYTES}-byte input limit")

    try:
        import atif
    except ImportError as exc:
        raise InputError(_install_message()) from exc

    try:
        limits = atif.ReadLimits(
            max_line_bytes=MAX_INPUT_BYTES,
            max_document_bytes=MAX_INPUT_BYTES,
            max_total_bytes=MAX_INPUT_BYTES,
        )
        events = atif.load(source, format="v2_events", limits=limits)
        trajectories = atif.hydrate(atif.consolidate(events), recompute=False)
        from .atif import load_atif_text

        return load_atif_text(atif.dumps(trajectories))
    except ImportError as exc:
        raise InputError(_install_message()) from exc
    except (atif.errors.AtifError, ValueError) as exc:
        raise InputError("invalid or incomplete ATIF event file") from exc
    except OSError as exc:
        raise InputError("could not consolidate ATIF event file") from exc
