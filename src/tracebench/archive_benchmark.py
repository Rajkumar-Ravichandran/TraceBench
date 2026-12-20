"""Measure local archive size, runtime, and byte-exact restore for trace files."""

from __future__ import annotations

import gzip
import hashlib
import html
import importlib
import lzma
import math
import os
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .errors import InputError

ILOGS_MODEL_BYTES = {"default": 405_000_000, "long": 508_000_000}


def _input_files(source: Path) -> list[Path]:
    if source.is_symlink():
        raise InputError("archive benchmark input cannot be a symbolic link")
    if source.is_file():
        return [source]
    if not source.is_dir():
        raise InputError(f"archive benchmark input is not a file or directory: {source}")

    paths = sorted(source.rglob("*"))
    if any(path.is_symlink() for path in paths):
        raise InputError("archive benchmark directories cannot contain symbolic links")
    files = [path for path in paths if path.is_file()]
    if not files:
        raise InputError("archive benchmark input directory contains no regular files")
    return files


def _compress_gzip(source: Path, archive: Path) -> None:
    with (
        source.open("rb") as input_stream,
        archive.open("wb") as archive_stream,
        gzip.GzipFile(fileobj=archive_stream, mode="wb", compresslevel=9, mtime=0) as output_stream,
    ):
        shutil.copyfileobj(input_stream, output_stream)


def _decompress_gzip(archive: Path, restored: Path) -> None:
    with gzip.open(archive, "rb") as input_stream, restored.open("wb") as output_stream:
        shutil.copyfileobj(input_stream, output_stream)


def _compress_xz(source: Path, archive: Path) -> None:
    with source.open("rb") as input_stream, lzma.LZMAFile(archive, "wb", preset=9) as output_stream:
        shutil.copyfileobj(input_stream, output_stream)


def _decompress_xz(archive: Path, restored: Path) -> None:
    with lzma.open(archive, "rb") as input_stream, restored.open("wb") as output_stream:
        shutil.copyfileobj(input_stream, output_stream)


def _file_fingerprint(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _measure_codec(
    files: list[Path],
    *,
    expected_fingerprints: list[tuple[int, str]],
    label: str,
    compress: Callable[[Path, Path], None],
    decompress: Callable[[Path, Path], None],
    model_bytes: int = 0,
    model_share_count: int = 1,
) -> dict[str, Any]:
    input_bytes = 0
    archive_bytes = 0
    compression_seconds = 0.0
    decompression_seconds = 0.0
    round_trip_verified = True
    source_unchanged = True

    with tempfile.TemporaryDirectory(prefix="tracebench-archive-") as temporary:
        root = Path(temporary)
        for index, source in enumerate(files, start=1):
            original_size, original_digest = expected_fingerprints[index - 1]
            current_size, current_digest = _file_fingerprint(source)
            source_unchanged &= current_size == original_size and current_digest == original_digest
            input_bytes += original_size
            archive = root / f"input-{index:05d}.archive"
            restored = root / f"input-{index:05d}.restored"

            started = time.perf_counter()
            compress(source, archive)
            compression_seconds += time.perf_counter() - started
            archive_bytes += archive.stat().st_size

            started = time.perf_counter()
            decompress(archive, restored)
            decompression_seconds += time.perf_counter() - started
            restored_size, restored_digest = _file_fingerprint(restored)
            final_size, final_digest = _file_fingerprint(source)
            round_trip_verified &= restored_size == original_size and restored_digest == original_digest
            source_unchanged &= final_size == original_size and final_digest == original_digest

    model_allocation_bytes = math.ceil(model_bytes / model_share_count) if model_bytes else 0
    total_storage_bytes = archive_bytes + model_allocation_bytes
    return {
        "codec": label,
        "input_bytes": input_bytes,
        "archive_bytes": archive_bytes,
        "model_bytes": model_bytes,
        "model_share_count": model_share_count if model_bytes else 0,
        "model_allocation_bytes": model_allocation_bytes,
        "total_storage_bytes": total_storage_bytes,
        "compression_ratio": round(input_bytes / archive_bytes, 6) if archive_bytes else 1.0,
        "compression_seconds": round(compression_seconds, 6),
        "decompression_seconds": round(decompression_seconds, 6),
        "round_trip_verified": bool(round_trip_verified),
        "source_unchanged": bool(source_unchanged),
    }


def evaluate_archive_benchmark(
    source: Path,
    *,
    include_ilogs: bool = False,
    ilogs_coder: str = "default",
    model_bytes: int | None = None,
    model_share_count: int = 1,
    ilogs_device: str | None = None,
) -> dict[str, Any]:
    """Benchmark gzip, xz, and optionally ilogs without exposing input names or content."""
    if ilogs_coder not in ILOGS_MODEL_BYTES:
        raise InputError("ilogs coder must be 'default' or 'long'")
    if model_share_count < 1:
        raise InputError("model share count must be at least 1")
    if model_bytes is not None and model_bytes < 0:
        raise InputError("model storage bytes cannot be negative")
    if model_bytes is not None and not include_ilogs:
        raise InputError("model storage bytes require --include-ilogs")
    if ilogs_device not in (None, "auto", "cpu", "mps", "cuda"):
        raise InputError("ilogs device must be auto, cpu, mps, or cuda")

    files = _input_files(source)
    expected_fingerprints = [_file_fingerprint(path) for path in files]
    results = [
        _measure_codec(
            files, expected_fingerprints=expected_fingerprints,
            label="gzip-9", compress=_compress_gzip, decompress=_decompress_gzip,
        ),
        _measure_codec(
            files, expected_fingerprints=expected_fingerprints,
            label="xz-9", compress=_compress_xz, decompress=_decompress_xz,
        ),
    ]

    model_assumption: dict[str, Any] | None = None
    if include_ilogs:
        old_device = os.environ.get("ILOGS_DEVICE")
        if ilogs_device == "auto":
            os.environ.pop("ILOGS_DEVICE", None)
        elif ilogs_device is not None:
            os.environ["ILOGS_DEVICE"] = ilogs_device
        try:
            try:
                ilogs = importlib.import_module("ilogs")
            except ImportError as exc:
                raise InputError(
                    "ilogs is not installed; install TraceBench with 'pip install "
                    "tracebench[compression]' and retry"
                ) from exc

            estimated_model_bytes = (
                model_bytes if model_bytes is not None else ILOGS_MODEL_BYTES[ilogs_coder]
            )
            results.append(_measure_codec(
                files,
                expected_fingerprints=expected_fingerprints,
                label=f"ilogs-{ilogs_coder}",
                compress=lambda input_path, archive_path: ilogs.compress_file(
                    input_path, archive_path, coder=ilogs_coder
                ),
                decompress=lambda archive_path, restored_path: ilogs.decompress_file(
                    archive_path, restored_path
                ),
                model_bytes=estimated_model_bytes,
                model_share_count=model_share_count,
            ))
        finally:
            if old_device is None:
                os.environ.pop("ILOGS_DEVICE", None)
            else:
                os.environ["ILOGS_DEVICE"] = old_device
        model_assumption = {
            "source": "ilogs 0.1.2 documentation; estimated model weight size",
            "coder": ilogs_coder,
            "model_bytes": estimated_model_bytes,
            "share_count": model_share_count,
            "allocation_bytes_per_share": math.ceil(estimated_model_bytes / model_share_count),
            "timing_scope": (
                "Includes model startup and any first-run model download during this invocation."
            ),
        }

    xz_total = next(item["total_storage_bytes"] for item in results if item["codec"] == "xz-9")
    for item in results:
        item["storage_difference_vs_xz_bytes"] = xz_total - item["total_storage_bytes"]

    passed = all(item["round_trip_verified"] and item["source_unchanged"] for item in results)
    smallest = min(results, key=lambda item: item["total_storage_bytes"])
    return {
        "schema_version": 1,
        "benchmark": "trace-archive-economics",
        "status": "pass" if passed else "fail",
        "input": {
            "file_count": len(files),
            "total_bytes": results[0]["input_bytes"],
        },
        "smallest_total_storage_codec": smallest["codec"],
        "results": results,
        "model_assumption": model_assumption,
        "privacy": "Reports omit input paths, file names, file contents, and content hashes.",
    }


def render_archive_html(report: dict[str, Any]) -> str:
    rows = []
    for item in report["results"]:
        verified = "Pass" if item["round_trip_verified"] and item["source_unchanged"] else "Fail"
        rows.append(
            "<tr>"
            f"<th scope=\"row\">{html.escape(item['codec'])}</th>"
            f"<td>{item['archive_bytes']:,}</td>"
            f"<td>{item['model_allocation_bytes']:,}</td>"
            f"<td>{item['total_storage_bytes']:,}</td>"
            f"<td>{item['compression_ratio']:.3f}×</td>"
            f"<td>{item['compression_seconds']:.3f}s</td>"
            f"<td>{item['decompression_seconds']:.3f}s</td>"
            f"<td>{verified}</td>"
            "</tr>"
        )
    model_note = ""
    if report["model_assumption"]:
        details = report["model_assumption"]
        model_note = (
            "<p>ilogs model storage is an estimate. The allocation divides one model copy "
            f"across {details['share_count']:,} benchmark sets. Compression timing includes "
            "model startup and any first-run download during this invocation.</p>"
        )
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Trace archive economics</title>
<style>
body{margin:0;background:#f4f7fb;color:#172033;font:16px/1.5 system-ui,sans-serif}main{max-width:1050px;margin:48px auto;padding:32px;background:white;border:1px solid #dbe2ea;border-radius:16px;box-shadow:0 12px 40px #22324a12}h1{font-size:30px;margin:0}p{color:#526174}.summary{display:flex;gap:16px;margin:24px 0}.card{padding:16px 20px;background:#f7f9fc;border:1px solid #e2e8f0;border-radius:12px}.card strong{display:block;font-size:22px}table{width:100%;border-collapse:collapse;margin-top:20px}caption{text-align:left;font-weight:700;margin-bottom:10px}th,td{padding:12px 10px;border-bottom:1px solid #e2e8f0;text-align:right;white-space:nowrap}th:first-child,td:first-child{text-align:left}thead{background:#f7f9fc}tfoot{font-size:13px;color:#526174}@media(max-width:760px){main{margin:12px;padding:18px;overflow:auto}.summary{flex-wrap:wrap}table{font-size:13px}}
</style></head><body><main>
<h1>Trace archive economics</h1>
<p>Measured local compression, exact restore checks, and estimated model storage.</p>
<section class="summary" aria-label="Benchmark summary">
<div class="card"><span>Input files</span><strong>""" + f"{report['input']['file_count']:,}</strong></div>""" + f"<div class=\"card\"><span>Input bytes</span><strong>{report['input']['total_bytes']:,}</strong></div>" + f"<div class=\"card\"><span>Lowest total storage</span><strong>{html.escape(report['smallest_total_storage_codec'])}</strong></div>" + """</section>
<table><caption>Compression and restore results</caption><thead><tr><th scope="col">Codec</th><th scope="col">Archive bytes</th><th scope="col">Model allocation</th><th scope="col">Total storage</th><th scope="col">Ratio</th><th scope="col">Compress</th><th scope="col">Restore</th><th scope="col">Exact</th></tr></thead><tbody>""" + "".join(rows) + """</tbody></table>
""" + model_note + f"<p>{html.escape(report['privacy'])}</p>" + """</main></body></html>"""
