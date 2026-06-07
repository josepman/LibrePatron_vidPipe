#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Tuple

from slugify import slugify


@dataclass
class Chapter:
    index: int
    start: float
    end: Optional[float]
    title: str


@dataclass
class Caption:
    start: float
    end: float
    text: str


TIME_RE = re.compile(
    r"^(?P<t>(?:\d{1,2}:)?\d{1,2}:\d{2})(?:[\.,]\d+)?\s+[-–—]?\s*(?P<title>.+)$"
)


def parse_time_to_seconds(t: str) -> float:
    t = t.replace(",", ".").strip()
    parts = t.split(":")

    if len(parts) == 2:
        h, m, s = 0, int(parts[0]), float(parts[1])
    elif len(parts) == 3:
        h, m, s = int(parts[0]), int(parts[1]), float(parts[2])
    else:
        raise ValueError(f"Bad time format: {t}")

    return h * 3600 + m * 60 + s


def seconds_to_ffmpeg(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t - h * 3600 - m * 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def seconds_to_srt(t: float) -> str:
    if t < 0:
        t = 0

    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int(round((t - int(t)) * 1000))

    if ms == 1000:
        s += 1
        ms = 0

    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def read_chapters(path: Path) -> List[Chapter]:
    rows: List[Tuple[float, str]] = []

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if not line or line.startswith("#"):
            continue

        m = TIME_RE.match(line)
        if not m:
            raise ValueError(f"Cannot parse chapter line: {line}")

        rows.append(
            (
                parse_time_to_seconds(m.group("t")),
                m.group("title").strip(),
            )
        )

    chapters = []
    for i, (start, title) in enumerate(rows):
        end = rows[i + 1][0] if i + 1 < len(rows) else None
        chapters.append(Chapter(i, start, end, title))

    return chapters


def parse_srt_time(t: str) -> float:
    hms, ms = t.strip().replace(".", ",").split(",")
    h, m, s = [int(x) for x in hms.split(":")]
    return h * 3600 + m * 60 + s + int(ms) / 1000


def read_srt(path: Optional[Path]) -> List[Caption]:
    if not path or not path.exists():
        return []

    txt = path.read_text(encoding="utf-8-sig", errors="replace")
    blocks = re.split(r"\n\s*\n", txt.strip())
    caps: List[Caption] = []

    for block in blocks:
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]

        if not lines:
            continue

        time_line = next((line for line in lines if "-->" in line), None)

        if not time_line:
            continue

        idx = lines.index(time_line)
        start_s, end_s = [
            x.strip().split()[0] for x in time_line.split("-->")[:2]
        ]
        text = "\n".join(lines[idx + 1:]).strip()

        caps.append(
            Caption(
                parse_srt_time(start_s),
                parse_srt_time(end_s),
                text,
            )
        )

    return caps


def captions_for_range(
    captions: List[Caption],
    start: float,
    end: Optional[float],
) -> List[Caption]:
    endv = float("inf") if end is None else end
    out: List[Caption] = []

    for c in captions:
        if c.end <= start or c.start >= endv:
            continue

        ns = max(c.start, start) - start
        ne = min(c.end, endv) - start

        if ne > ns:
            out.append(Caption(ns, ne, c.text))

    return out


def write_srt(captions: List[Caption], path: Path):
    with path.open("w", encoding="utf-8") as f:
        for i, c in enumerate(captions, 1):
            f.write(
                f"{i}\n"
                f"{seconds_to_srt(c.start)} --> {seconds_to_srt(c.end)}\n"
                f"{c.text}\n\n"
            )


def shquote(s: str) -> str:
    return "'" + s.replace("'", "'\\''") + "'" if re.search(r"\s", s) else s


def run(cmd: list[str], dry_run=False):
    print(" ".join([shquote(str(x)) for x in cmd]))

    if not dry_run:
        subprocess.run(cmd, check=True)


def ffprobe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    return float(result.stdout.strip())


def has_audio_stream(path: Path) -> bool:
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return bool(result.stdout.strip())
    except Exception:
        return False


def transcript_text(captions: List[Caption], max_chars=3500) -> str:
    text = " ".join(
        re.sub(r"<[^>]+>", "", c.text).replace("\n", " ") for c in captions
    )
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def simple_transcript_summary(
    captions: List[Caption],
    max_chars=650,
    num_sentences=2,
) -> str:
    text = transcript_text(captions, max_chars=max_chars)

    if not text:
        return ""

    sentences = re.split(r"(?<=[.!?¿])\s+", text)
    summary = " ".join(sentences[:num_sentences]).strip()

    if len(summary) < 80 and len(text) > len(summary):
        summary = text[:max_chars]

    if len(summary) > max_chars:
        summary = summary[:max_chars].rsplit(" ", 1)[0] + "…"

    return summary


def ai_transcript_summary(title: str, captions: List[Caption], desc_cfg: dict) -> str:
    transcript = transcript_text(
        captions,
        max_chars=desc_cfg.get("max_transcript_chars", 3500),
    )

    if not transcript:
        return ""

    provider = desc_cfg.get("ai_provider", "openai")
    model = desc_cfg.get("ai_model", "gpt-4o-mini")

    if provider != "openai":
        raise ValueError(f"Unsupported AI provider: {provider}")

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    from openai import OpenAI

    client = OpenAI(api_key=api_key)

    prompt = f"""
Eres editor de YouTube para un canal de aventura, overland y viajes llamado Libre Patrón.

Genera una descripción breve y natural para un clip de podcast.

Título del clip:
{title}

Transcripción del clip:
{transcript}

Instrucciones:
- Escribe en español.
- Máximo 2 frases.
- No inventes información que no aparezca en la transcripción.
- No uses frases genéricas tipo "en este vídeo hablamos sobre".
- Resume el tema real del fragmento de forma atractiva.
- Tono: documental, cercano, curioso, no sensacionalista.
"""

    response = client.responses.create(
        model=model,
        input=prompt,
    )

    return response.output_text.strip()


def build_description(
    title: str,
    clip_caps: List[Caption],
    header: str,
    footer: str,
    desc_cfg: dict,
    original_video_url: str = "",
) -> str:
    mode = desc_cfg.get("mode", "simple")

    if mode == "none":
        short = ""

    elif mode == "ai":
        try:
            short = ai_transcript_summary(title, clip_caps, desc_cfg)
        except Exception as e:
            print(f"[WARN] AI summary failed for '{title}': {e}")

            if desc_cfg.get("fallback_to_simple_if_ai_fails", True):
                short = simple_transcript_summary(
                    clip_caps,
                    desc_cfg.get("max_transcript_chars", 650),
                    desc_cfg.get("num_sentences", 2),
                )
            else:
                short = ""

    else:
        short = simple_transcript_summary(
            clip_caps,
            desc_cfg.get("max_transcript_chars", 650),
            desc_cfg.get("num_sentences", 2),
        )

    if not short and desc_cfg.get("fallback_to_title_if_summary_empty", True):
        short = title

    ctx = {
        "title": title,
        "summary": short,
        "original_video_url": original_video_url or "__ORIGINAL_VIDEO_URL__",
    }

    parts = []

    if header:
        parts.append(header.format(**ctx).strip())

    if short and "{summary}" not in header:
        parts.append(short)

    if footer:
        parts.append(footer.format(**ctx).strip())

    return "\n\n".join(p for p in parts if p).strip() + "\n"


def build_title(chapter_title: str, cfg: dict) -> str:
    title_cfg = cfg.get("title", {})
    prefix = title_cfg.get("prefix", "").strip()
    suffix = title_cfg.get("suffix", "").strip()

    title = chapter_title.strip()

    if prefix:
        title = f"{prefix} {title}"

    if suffix:
        title = f"{title}{suffix}"

    return title


def cut_clip(
    video: Path,
    raw_clip: Path,
    start: float,
    end: Optional[float],
    cfg: dict,
    dry_run=False,
):
    export_cfg = cfg.get("clip_export", {})
    precise_cut = export_cfg.get("precise_cut", False)
    end_padding = float(export_cfg.get("end_padding_seconds", 0.0))

    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        seconds_to_ffmpeg(start),
        "-i",
        str(video),
    ]

    duration = None

    if end is not None:
        duration = max(0.1, (end - start) + end_padding)
        cmd += ["-t", seconds_to_ffmpeg(duration)]

    fade_cfg = export_cfg.get("fade_out", {})
    fade_enabled = bool(fade_cfg.get("enabled", False))
    fade_duration = float(fade_cfg.get("duration_seconds", 1.0))

    video_filters = []
    audio_filters = []

    if precise_cut and fade_enabled and duration is not None and duration > fade_duration:
        fade_start = max(0.0, duration - fade_duration)
        video_filters.append(
            f"fade=t=out:st={fade_start:.3f}:d={fade_duration:.3f}"
        )
        audio_filters.append(
            f"afade=t=out:st={fade_start:.3f}:d={fade_duration:.3f}"
        )

    if precise_cut:
        if video_filters:
            cmd += ["-vf", ",".join(video_filters)]

        if audio_filters:
            cmd += ["-af", ",".join(audio_filters)]

        cmd += [
            "-c:v",
            export_cfg.get("video_codec", "libx264"),
            "-preset",
            export_cfg.get("preset", "veryfast"),
            "-crf",
            str(export_cfg.get("crf", 18)),
            "-c:a",
            export_cfg.get("audio_codec", "aac"),
            "-b:a",
            export_cfg.get("audio_bitrate", "192k"),
            "-avoid_negative_ts",
            "make_zero",
            str(raw_clip),
        ]
    else:
        cmd += [
            "-c",
            "copy",
            "-avoid_negative_ts",
            "make_zero",
            str(raw_clip),
        ]

    run(cmd, dry_run)


def concat_with_intro_outro(
    main_clip: Path,
    output_clip: Path,
    intro: str,
    outro: str,
    cfg: dict,
    dry_run=False,
):
    export_cfg = cfg.get("clip_export", {})
    width = int(export_cfg.get("output_width", 1920))
    height = int(export_cfg.get("output_height", 1080))
    fps = int(export_cfg.get("output_fps", 30))

    inputs: List[Path] = []

    if intro:
        inputs.append(Path(intro).expanduser())

    inputs.append(main_clip)

    if outro:
        inputs.append(Path(outro).expanduser())

    cmd = ["ffmpeg", "-y"]

    for p in inputs:
        cmd += ["-i", str(p)]

    filter_parts = []
    concat_labels = []

    for i, p in enumerate(inputs):
        duration = ffprobe_duration(p)

        filter_parts.append(
            f"[{i}:v]"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
            f"fps={fps},"
            f"format=yuv420p,"
            f"setpts=PTS-STARTPTS"
            f"[v{i}]"
        )

        if has_audio_stream(p):
            filter_parts.append(
                f"[{i}:a]"
                f"aformat=sample_rates=48000:channel_layouts=stereo,"
                f"asetpts=PTS-STARTPTS"
                f"[a{i}]"
            )
        else:
            filter_parts.append(
                f"anullsrc=channel_layout=stereo:sample_rate=48000,"
                f"atrim=duration={duration:.3f},"
                f"asetpts=PTS-STARTPTS"
                f"[a{i}]"
            )

        concat_labels.append(f"[v{i}][a{i}]")

    filter_complex = (
        ";".join(filter_parts)
        + ";"
        + "".join(concat_labels)
        + f"concat=n={len(inputs)}:v=1:a=1[v][a]"
    )

    cmd += [
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(output_clip),
    ]

    run(cmd, dry_run)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))

    video = Path(cfg["video_path"]).expanduser()
    chapters_path = Path(cfg["chapters_path"]).expanduser()
    srt_path = (
        Path(cfg.get("srt_path", "")).expanduser()
        if cfg.get("srt_path")
        else None
    )

    outdir = Path(cfg["output_dir"]).expanduser()
    clips_dir = outdir / "clips"
    srt_dir = outdir / "subtitles"
    desc_dir = outdir / "descriptions"

    for d in [clips_dir, srt_dir, desc_dir]:
        d.mkdir(parents=True, exist_ok=True)

    chapters = read_chapters(chapters_path)
    captions = read_srt(srt_path)

    header = (
        Path(cfg.get("header_template", "")).read_text(encoding="utf-8")
        if cfg.get("header_template")
        else ""
    )
    footer = (
        Path(cfg.get("footer_template", "")).read_text(encoding="utf-8")
        if cfg.get("footer_template")
        else ""
    )

    metadata = []

    publish_at = None
    sched = cfg.get("schedule", {})

    if sched.get("enabled"):
        publish_at = datetime.fromisoformat(sched["start_datetime"])

    for ch in chapters:
        slug = slugify(ch.title, lowercase=True, max_length=60) or f"clip_{ch.index:02d}"
        base = f"{ch.index:02d}_{slug}"

        raw_clip = clips_dir / f"{base}.raw.mp4"
        final_clip = clips_dir / f"{base}.mp4"
        srt_out = srt_dir / f"{base}.srt"
        desc_out = desc_dir / f"{base}.txt"

        end_padding = float(cfg.get("clip_export", {}).get("end_padding_seconds", 0.0))
        end_for_srt = ch.end + end_padding if ch.end is not None else None

        clip_caps = captions_for_range(captions, ch.start, end_for_srt)
        write_srt(clip_caps, srt_out)

        if args.force or not final_clip.exists():
            cut_clip(video, raw_clip, ch.start, ch.end, cfg, args.dry_run)

            if cfg.get("intro_video") or cfg.get("outro_video"):
                concat_with_intro_outro(
                    raw_clip,
                    final_clip,
                    cfg.get("intro_video", ""),
                    cfg.get("outro_video", ""),
                    cfg,
                    args.dry_run,
                )

                if not args.dry_run and raw_clip.exists():
                    raw_clip.unlink()

            else:
                if not args.dry_run:
                    raw_clip.replace(final_clip)

        title = build_title(ch.title, cfg)

        desc = build_description(
            title,
            clip_caps,
            header,
            footer,
            cfg.get("description", {}),
            cfg.get("original_video_url", ""),
        )

        desc_out.write_text(desc, encoding="utf-8")

        row = {
            "index": ch.index,
            "video_file": str(final_clip),
            "subtitle_file": str(srt_out),
            "title": title,
            "description_file": str(desc_out),
            "privacy_status": cfg.get("privacy_status", "private"),
            "category_id": str(cfg.get("category_id", "22")),
            "language": cfg.get("language", "es"),
            "tags": ",".join(cfg.get("default_tags", [])),
            "publish_at": "",
            "original_video_url": cfg.get("original_video_url", "")
            or "__ORIGINAL_VIDEO_URL__",
        }

        if publish_at:
            row["privacy_status"] = "private"
            row["publish_at"] = publish_at.isoformat()
            publish_at += timedelta(days=int(sched.get("every_days", 2)))

        metadata.append(row)

    meta_path = outdir / "metadata.csv"

    with meta_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(metadata[0].keys()))
        w.writeheader()
        w.writerows(metadata)

    print(f"\nDone. Metadata: {meta_path}")


if __name__ == "__main__":
    main()