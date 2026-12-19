"""0-token local demo generator for NeonForge human services (TTS + bilingual SRT + MP4)."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parent.parent
DEMOS_DIR = Path(__file__).resolve().parent / "demos"
sys.path.insert(0, str(LAB_ROOT / "products"))

from tts_normalizer import normalize_for_tts  # noqa: E402

SAMPLE_VI_SCRIPT = (
    "Chào bạn, đây là bản thu mẫu giọng đọc tiếng Việt đạt chuẩn âm lượng trừ 16 LUFS. "
    "Hệ thống hỗ trợ đọc tự nhiên các số liệu, ngày 20 tháng 12 năm 2026, và thuật ngữ chuyên ngành rõ ràng."
)

SAMPLE_SRT = """1
00:00:00,000 --> 00:00:04,200
Chào bạn, đây là bản thu mẫu giọng đọc tiếng Việt chuẩn -16 LUFS.
Hello, this is a Vietnamese voiceover sample mastered at -16 LUFS.

2
00:00:04,200 --> 00:00:09,500
Hỗ trợ phụ đề song ngữ, xử lý số liệu và thuật ngữ chuyên ngành rõ ràng.
Supports bilingual subtitles, accurate numbers, and clean technical terms.
"""


def generate_text_and_srt(demos_dir: Path = DEMOS_DIR) -> tuple[Path, Path]:
    """Write normalized script sample and bilingual SRT file."""
    demos_dir.mkdir(parents=True, exist_ok=True)
    norm_path = demos_dir / "demo_normalized_sample.txt"
    raw_en = "In Chapter IV, e.g. 2026-12-20, revenue grew 35% to $20.00 [1] at https://example.com."
    norm_path.write_text(
        f"VI Script:\n{SAMPLE_VI_SCRIPT}\n\nEN Normalized Sample:\n{normalize_for_tts(raw_en)}\n",
        encoding="utf-8",
    )
    srt_path = demos_dir / "demo_bilingual.srt"
    srt_path.write_text(SAMPLE_SRT, encoding="utf-8")
    return norm_path, srt_path


def generate_voice_and_video(
    demos_dir: Path = DEMOS_DIR,
    voice: str = "Hải Đăng",
    with_media: bool = True,
) -> dict[str, str]:
    """Create local MP3 voiceover and optional 9:16 demo MP4 using local CLI tools."""
    norm_path, srt_path = generate_text_and_srt(demos_dir)
    out: dict[str, str] = {"script": str(norm_path), "srt": str(srt_path)}
    if not with_media:
        return out

    vieneu_bin = shutil.which("vieneu-tts") or str(Path.home() / ".local/bin/vieneu-tts")
    ffmpeg_bin = shutil.which("ffmpeg") or str(Path.home() / ".local/bin/ffmpeg")
    mp3_path = demos_dir / "demo_voiceover_vi.mp3"
    if Path(vieneu_bin).exists():
        subprocess.run(
            [vieneu_bin, "--voice", voice, "--text", SAMPLE_VI_SCRIPT, "-o", str(mp3_path)],
            check=True,
            timeout=90,
        )
        out["audio"] = str(mp3_path)

    if mp3_path.exists() and Path(ffmpeg_bin).exists():
        mp4_path = demos_dir / "demo_short_9x16.mp4"
        escaped_srt = str(srt_path).replace("\\", "\\\\").replace(":", "\\:")
        cmd = [
            ffmpeg_bin, "-y",
            "-f", "lavfi", "-i", "color=c=#0f172a:s=720x1280:d=15",
            "-i", str(mp3_path),
            "-map", "0:v:0", "-map", "1:a:0",
            "-vf", f"subtitles='{escaped_srt}':force_style='FontSize=18,PrimaryColour=&H00FFFFFF,Outline=2'",
            "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "44100", "-b:a", "128k", str(mp4_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
        if proc.returncode != 0:
            # Fallback if ffmpeg lacks libass subtitles filter
            fallback = [
                ffmpeg_bin, "-y",
                "-f", "lavfi", "-i", "color=c=#0f172a:s=720x1280:d=15",
                "-i", str(mp3_path),
                "-map", "0:v:0", "-map", "1:a:0",
                "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "44100", "-b:a", "128k", str(mp4_path),
            ]
            subprocess.run(fallback, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        out["video"] = str(mp4_path)
    return out


def main() -> None:
    """CLI entrypoint to generate NeonForge Studio demo artifacts."""
    parser = argparse.ArgumentParser(description="Generate local service demos")
    parser.add_argument("--no-media", action="store_true", help="Only generate text & SRT files")
    parser.add_argument("--voice", default="Hải Đăng", help="VieNeu-TTS preset voice")
    args = parser.parse_args()
    result = generate_voice_and_video(voice=args.voice, with_media=not args.no_media)
    for k, v in result.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
