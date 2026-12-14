from __future__ import annotations

"""
Render authentic captured terminal stdout into clean high-DPI PNG images
for embedding in the Day 17 (FS09) deliverable document.
"""

import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def load_mono_font(size: int = 18) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        Path("C:/Windows/Fonts/consola.ttf"),
        Path("C:/Windows/Fonts/lucon.ttf"),
        Path("C:/Windows/Fonts/cour.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def render_terminal_png(
    title: str,
    text: str,
    out_path: Path,
    max_cols: int = 96,
    font_size: int = 17,
) -> Path:
    font = load_mono_font(font_size)
    title_font = load_mono_font(15)

    wrapped_lines: list[str] = []
    for raw_line in text.rstrip("\n").splitlines():
        if not raw_line:
            wrapped_lines.append("")
        else:
            wrapped_lines.extend(textwrap.wrap(raw_line, width=max_cols, replace_whitespace=False) or [""])

    line_height = int(font_size * 1.42)
    char_width = font.getlength("M")
    content_width = max(int(char_width * max_cols), 760)
    pad_x = 24
    header_h = 38
    pad_y = 18

    width = content_width + pad_x * 2
    height = header_h + pad_y * 2 + max(len(wrapped_lines), 4) * line_height + 10

    img = Image.new("RGB", (width, height), "#0f172a")
    draw = ImageDraw.Draw(img)

    # Header bar
    draw.rectangle([(0, 0), (width, header_h)], fill="#1e293b")
    draw.line([(0, header_h), (width, header_h)], fill="#334155", width=1)
    draw.text((16, 10), title, fill="#e2e8f0", font=title_font)

    # Body text with subtle semantic coloring
    y = header_h + pad_y
    for line in wrapped_lines:
        color = "#e2e8f0"
        lower = line.lower()
        if line.startswith("===") or line.startswith("---"):
            color = "#93c5fd"
        elif line.startswith("$") or line.startswith("PS "):
            color = "#fde68a"
        elif any(tok in lower for tok in ("422", "before fix", "self-match bug", "traceback", "failed")):
            color = "#fca5a5"
        elif "passed" in lower or "pass" in lower or "100%" in lower or "target <1500ms: pass" in lower:
            color = "#86efac"

        draw.text((pad_x, y), line, fill=color, font=font)
        y += line_height

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path
