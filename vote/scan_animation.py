"""Animated full-screen scan overlay for the MOTM Vote QA tool.

The overlay is pure HTML/CSS: the normal and cursed frames cross-fade behind a
scan sweep, while a lavender aura and eye highlights pulse. The two PNGs are
downscaled in memory and inlined as alpha-preserving WebP data URIs, so the
snippet is self-contained and needs no Streamlit static-file setup.

The animation is intentionally always enabled (including when the OS reports
``prefers-reduced-motion: reduce``) because it is the tool's only live progress
indicator while a blocking scan runs.
"""

from __future__ import annotations

import base64
import html as html_lib
from functools import lru_cache
from io import BytesIO
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
ASSETS_DIR = BASE_DIR / "assets"
TEMPLATE_PATH = Path(__file__).with_name("scan_loader.html")
NORMAL_FRAME = ASSETS_DIR / "logo_normal.png"
CURSED_FRAME = ASSETS_DIR / "logo_cursed.png"

DEFAULT_LABEL = "Đang quét danh sách"
DEFAULT_SIZE_PX = 220
FRAME_WIDTH_PX = 300


@lru_cache(maxsize=8)
def _frame_data_uri(
    path_str: str,
    _mtime: float,
    target_width: int = FRAME_WIDTH_PX,
) -> str:
    from PIL import Image

    with Image.open(path_str) as source:
        frame = source.convert("RGBA")
    if frame.width > target_width:
        height = max(1, round(frame.height * target_width / frame.width))
        frame = frame.resize((target_width, height), Image.LANCZOS)
    buffer = BytesIO()
    try:
        # method=6 (the slowest preset) blocks the first overlay render for
        # ~2s per frame because the data URIs are built before the loader is
        # emitted.  method=4 is visually identical at this size but ~100x
        # faster on a cold process.
        frame.save(buffer, format="WEBP", quality=92, method=4)
        mime = "image/webp"
    except (OSError, ValueError):
        buffer = BytesIO()
        frame.save(buffer, format="PNG", optimize=True)
        mime = "image/png"
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _data_uri(path: Path, target_width: int = FRAME_WIDTH_PX) -> str:
    return _frame_data_uri(str(path), path.stat().st_mtime, target_width)


def scan_loader_html(
    size_px: int = DEFAULT_SIZE_PX,
    label: str = DEFAULT_LABEL,
) -> str:
    """Return self-contained HTML/CSS for the full-screen scan overlay."""
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    size = max(80, int(size_px))
    return (
        template.replace("../assets/logo_normal.png", _data_uri(NORMAL_FRAME))
        .replace("../assets/logo_cursed.png", _data_uri(CURSED_FRAME))
        .replace("--motm-size: 220px;", f"--motm-size: {size}px;")
        .replace(DEFAULT_LABEL, html_lib.escape(label))
    )
