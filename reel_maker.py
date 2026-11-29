"""Matnli slaydlardan vertikal (1080x1920) mp4 video yasaydi. ffmpeg o'rnatilgan bo'lishi kerak."""
import random
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from config import MEDIA_DIR, settings

W, H = 1080, 1920
SECONDS_PER_SLIDE = 3.2

PALETTES = [
    ((20, 30, 60), (90, 60, 160)),
    ((10, 60, 70), (20, 140, 120)),
    ((60, 20, 40), (200, 80, 90)),
    ((25, 25, 25), (70, 70, 90)),
]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for path in (settings.font_path, "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/Library/Fonts/Arial Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if path and Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _gradient(c1, c2) -> Image.Image:
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    return img


def _wrap(draw, text, font, max_w) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        test = f"{cur} {word}".strip()
        if draw.textlength(test, font=font) <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _slide(text: str, idx: int, total: int, palette) -> Image.Image:
    img = _gradient(*palette)
    d = ImageDraw.Draw(img)
    size = 96 if idx == 0 else 80
    font = _font(size)
    lines = _wrap(d, text, font, W - 160)
    line_h = size + 24
    y = (H - line_h * len(lines)) // 2
    for ln in lines:
        w = d.textlength(ln, font=font)
        d.text(((W - w) / 2, y), ln, font=font, fill="white")
        y += line_h
    # pastda progress chiziqchasi
    bar_w = (W - 160) * (idx + 1) / total
    d.rounded_rectangle([80, H - 140, W - 80, H - 124], 8, fill=(255, 255, 255, 60))
    d.rounded_rectangle([80, H - 140, 80 + bar_w, H - 124], 8, fill="white")
    return img


def make_video(slides: list[str]) -> Path:
    palette = random.choice(PALETTES)
    out = MEDIA_DIR / f"reel_{int(time.time())}.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lines = []
        for i, s in enumerate(slides):
            p = tmp / f"s{i}.png"
            _slide(s, i, len(slides), palette).save(p)
            lines.append(f"file '{p}'\nduration {SECONDS_PER_SLIDE}")
        lines.append(f"file '{tmp / f's{len(slides) - 1}.png'}'")  # concat demuxer talabi
        (tmp / "list.txt").write_text("\n".join(lines))
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"),
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-c:a", "aac",
                "-shortest", "-movflags", "+faststart", str(out),
            ],
            check=True,
            capture_output=True,
        )
    return out
