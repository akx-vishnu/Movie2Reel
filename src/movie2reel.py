import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
from dataclasses import dataclass

DEFAULT_FONT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "Quattrocento-Bold.ttf"
)
BACKGROUNDS = ("blur", "crop", "black")
# A last part shorter than this is evened out with the one before it.
MIN_LAST_PART = 10
# Playlist formats (hls, concat, dash) can make ffmpeg open other files, so only
# real video containers are accepted.
ALLOWED_FORMATS = {"mov", "mp4", "matroska", "webm", "avi", "mpegts", "mpeg", "flv", "asf", "ogg"}


class ReelError(Exception):
    """A problem the user can fix: bad input, bad option, unreadable video."""


@dataclass
class Options:
    input_file: str
    title: str
    output_dir: str = "output_reels"
    watermark: str = ""
    font_path: str = DEFAULT_FONT_PATH
    resolution: str = "1080x1920"
    duration: int = 59
    background: str = "blur"
    start: str = ""
    end: str = ""
    resume: bool = False


def parse_resolution(text):
    match = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", text or "")
    if not match:
        raise ReelError("Invalid resolution. Use WIDTHxHEIGHT, e.g. 1080x1920.")
    width, height = int(match.group(1)), int(match.group(2))
    if not (100 <= width <= 7680 and 100 <= height <= 7680):
        raise ReelError("Resolution must be between 100 and 7680 on each side.")
    if width % 2 or height % 2:
        raise ReelError("Width and height must be even numbers.")
    return width, height


def parse_time(text):
    """Accepts seconds ('90'), MM:SS or HH:MM:SS. Returns None for blank."""
    text = str(text or "").strip()
    if not text:
        return None
    if not re.fullmatch(r"(\d+:){0,2}\d+(\.\d+)?", text):
        raise ReelError(f"Invalid time '{text}'. Use seconds, MM:SS or HH:MM:SS.")
    seconds = 0.0
    for piece in text.split(":"):
        seconds = seconds * 60 + float(piece)
    return seconds


def safe_name(title):
    """Turns a title into a file name that cannot leave the output folder."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title)
    name = re.sub(r"\s+", "_", name.strip())
    return name[:80].strip("._") or "video"


def clean_text(text):
    return " ".join(str(text or "").split())


def probe_duration(input_file):
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,format_name:stream=codec_type",
        "-of", "json", input_file,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        data = json.loads(result.stdout)
        formats = set(data["format"]["format_name"].split(","))
        duration = float(data["format"]["duration"])
        has_video = any(s.get("codec_type") == "video" for s in data.get("streams", []))
    except (ValueError, KeyError):
        raise ReelError("Could not read the video. Is it a valid video file?")
    if not formats & ALLOWED_FORMATS:
        raise ReelError(f"Unsupported format: {', '.join(sorted(formats))}.")
    if not has_video or duration <= 0:
        raise ReelError("The file has no readable video.")
    return duration


def plan_parts(start, end, length):
    """Returns (start, length) for each part, evening out a tiny last part."""
    total = end - start
    count = max(1, math.ceil(total / length - 1e-6))
    parts = [[start + i * length, min(length, end - (start + i * length))] for i in range(count)]
    if count > 1 and parts[-1][1] < min(MIN_LAST_PART, length / 2):
        half = (parts[-2][1] + parts[-1][1]) / 2
        parts[-2][1] = half
        parts[-1] = [parts[-2][0] + half, half]
    return [tuple(p) for p in parts]


def _wrap_title(title, width, size):
    """Wraps the title, shrinking the font until it fits in three lines."""
    while True:
        chars = max(8, int(width * 0.9 / (size * 0.55)))
        lines = textwrap.wrap(title, chars)
        if len(lines) <= 3 or size <= 16:
            return lines[:3], size
        size -= 2


def _text_filters(workdir, title, watermark, part_number, width, height):
    """Writes each text to its own file so it never becomes part of the filter string."""
    scale = min(width / 1080, height / 1920)
    drawn = []

    def draw(name, text, size, color, y):
        with open(os.path.join(workdir, name), "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        border = max(1, round(2 * scale))
        drawn.append(
            f"drawtext=fontfile=font.ttf:textfile={name}:expansion=none:"
            f"fontcolor={color}:fontsize={size}:borderw={border}:bordercolor=black:"
            f"x=(w-text_w)/2:y={y}"
        )

    lines, size = _wrap_title(title, width, max(16, round(62 * scale)))
    bottom = round(height * 500 / 1920)
    for index, line in enumerate(lines):
        y = max(0, bottom - (len(lines) - 1 - index) * round(size * 1.25))
        draw(f"title{index}.txt", line, size, "white", y)

    draw("part.txt", f"Part {part_number}", max(12, round(48 * scale)), "white",
         height - round(height * 500 / 1920))

    if watermark:
        fitted = int(width * 0.9 / (len(watermark) * 0.6))
        draw("watermark.txt", watermark, max(10, min(round(42 * scale), fitted)), "white@0.85",
             height - round(height * 150 / 1920))
    return ",".join(drawn)


def build_filter(background, width, height, text_filters):
    box = int(height * 0.32) // 2 * 2
    fit = f"scale={width}:{box}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    cover = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    if background == "crop":
        chain = f"[0:v:0]{cover}"
    elif background == "black":
        chain = f"[0:v:0]{fit},pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    else:
        chain = (
            f"[0:v:0]split[bg][fg];[bg]{cover},gblur=sigma=30,eq=brightness=-0.15[back];"
            f"[fg]{fit}[front];[back][front]overlay=(W-w)/2:(H-h)/2"
        )
    return f"{chain},setsar=1,{text_filters}[v]"


def split_video(options, on_progress=None):
    """Splits a video into vertical reels.

    Returns (created_file_names, failures) where failures is a list of
    (part_number, ffmpeg_error).
    """
    title = clean_text(options.title)
    watermark = clean_text(options.watermark)[:60]
    if not title:
        raise ReelError("A title is required.")
    if len(title) > 150:
        raise ReelError("The title is too long (150 characters at most).")
    if options.duration <= 0:
        raise ReelError("Duration must be greater than 0.")
    if options.background not in BACKGROUNDS:
        raise ReelError(f"Background must be one of: {', '.join(BACKGROUNDS)}.")
    width, height = parse_resolution(options.resolution)

    input_file = os.path.abspath(options.input_file)
    output_dir = os.path.abspath(options.output_dir)
    font_path = os.path.abspath(options.font_path)
    if not os.path.isfile(input_file):
        raise ReelError(f"Input file not found: {input_file}")
    if not os.path.isfile(font_path):
        raise ReelError(f"Font file not found: {font_path}")

    total = probe_duration(input_file)
    start = parse_time(options.start) or 0.0
    end = parse_time(options.end)
    end = total if end is None else min(end, total)
    if start >= end:
        raise ReelError("The start time must be before the end time.")

    os.makedirs(output_dir, exist_ok=True)
    parts = plan_parts(start, end, options.duration)
    slug = safe_name(title)
    created, failures = [], []

    with tempfile.TemporaryDirectory() as workdir:
        # ffmpeg runs inside workdir, so the filter only holds plain relative names.
        shutil.copyfile(font_path, os.path.join(workdir, "font.ttf"))

        for number, (begin, length) in enumerate(parts, 1):
            name = f"{slug}_movie_part_{number}.mp4"
            target = os.path.join(output_dir, name)
            if options.resume and _already_made(output_dir, slug, name):
                if on_progress:
                    on_progress(number, len(parts))
                continue

            text_filters = _text_filters(workdir, title, watermark, number, width, height)
            partial = target + ".partial"
            cmd = [
                "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error",
                "-ss", f"{begin:.3f}", "-t", f"{length:.3f}", "-i", input_file,
                "-filter_complex", build_filter(options.background, width, height, text_filters),
                "-map", "[v]", "-map", "0:a:0?",
                "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart", "-f", "mp4", "-y", partial,
            ]
            result = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace")
            if result.returncode == 0:
                os.replace(partial, target)
                created.append(name)
            else:
                if os.path.exists(partial):
                    os.remove(partial)
                failures.append((number, result.stderr.strip()[-2000:]))
            if on_progress:
                on_progress(number, len(parts))

    return created, failures


def _already_made(output_dir, slug, name):
    if os.path.isfile(os.path.join(output_dir, name)):
        return True
    batch = re.compile(re.escape(slug) + r"_batch_\d+")
    return any(
        batch.fullmatch(entry) and os.path.isfile(os.path.join(output_dir, entry, name))
        for entry in os.listdir(output_dir)
    )
