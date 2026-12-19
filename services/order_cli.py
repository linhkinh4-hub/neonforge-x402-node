"""1-command local service order producer & 0-token QA (voice, video, pdf)."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SERVICES_ROOT = Path(__file__).resolve().parent
ORDERS_ROOT = SERVICES_ROOT / "orders"
LUFS_MIN = -18.5
LUFS_MAX = -14.0
_EBUR_I_RE = re.compile(r"Integrated loudness:\s*I:\s*([-+]?\d+(?:\.\d+)?)\s*LUFS", re.S)


def _bin(name: str) -> str:
    return shutil.which(name) or str(Path.home() / ".local" / "bin" / name)


def parse_ebur128_lufs(stderr_text: str) -> float | None:
    """Parse integrated loudness (I: X.X LUFS) from ffmpeg ebur128 output."""
    match = _EBUR_I_RE.search(stderr_text or "")
    return float(match.group(1)) if match else None


def measure_lufs(media_path: Path) -> float | None:
    """Measure integrated LUFS of an audio or video file using ffmpeg ebur128."""
    proc = subprocess.run(
        [_bin("ffmpeg"), "-i", str(media_path), "-af", "ebur128", "-f", "null", "-"],
        capture_output=True, text=True, timeout=60, check=False,
    )
    return parse_ebur128_lufs(proc.stderr or "")


def _order_dir(order_id: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9._-]+", "-", order_id.strip()).strip("-._")
    if not safe:
        raise ValueError("Invalid order ID")
    out = ORDERS_ROOT / safe
    out.mkdir(parents=True, exist_ok=True)
    return out


def produce_voice(order_id: str, text_file: Path, voice: str = "Hải Đăng") -> dict[str, Any]:
    """Synthesize Vietnamese voiceover via vieneu-tts and verify -16 LUFS broadcast loudness."""
    out_dir = _order_dir(order_id)
    text = text_file.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"Empty text file: {text_file}")
    mp3_path = out_dir / "voice.mp3"
    subprocess.run([_bin("vieneu-tts"), "--voice", voice, "--text", text, "-o", str(mp3_path)], check=True, timeout=180)
    size = mp3_path.stat().st_size if mp3_path.exists() else 0
    lufs = measure_lufs(mp3_path) if size > 0 else None
    ok = size > 0 and lufs is not None and LUFS_MIN <= lufs <= LUFS_MAX
    report = {"order": order_id, "kind": "voice", "output": str(mp3_path), "bytes": size, "lufs": lufs, "qa_pass": ok}
    (out_dir / "qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def produce_video(order_id: str, input_mp4: Path, srt_path: Path | None = None, cut_silence: bool = False) -> dict[str, Any]:
    """Optionally auto-cut silence via auto-editor, burn SRT, normalize -16 LUFS, and QA."""
    out_dir = _order_dir(order_id)
    src_media = input_mp4
    if cut_silence:
        cut_path = out_dir / "tmp_cut.mp4"
        subprocess.run([_bin("auto-editor"), str(input_mp4), "--margin", "0.2s", "-o", str(cut_path)], check=True, timeout=180)
        src_media = cut_path
    out_mp4 = out_dir / "output.mp4"
    cmd = [_bin("ffmpeg"), "-y", "-i", str(src_media), "-map", "0:v:0", "-map", "0:a:0"]
    if srt_path is not None and srt_path.exists():
        esc = str(srt_path).replace("\\", "\\\\").replace(":", "\\:")
        cmd += ["-vf", f"subtitles='{esc}':force_style='FontSize=18,PrimaryColour=&H00FFFFFF,Outline=2'"]
    cmd += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=9", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-b:a", "128k", str(out_mp4)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=240)
    size = out_mp4.stat().st_size if out_mp4.exists() else 0
    lufs = measure_lufs(out_mp4) if size > 0 else None
    ok = size > 0 and lufs is not None and LUFS_MIN <= lufs <= LUFS_MAX
    report = {"order": order_id, "kind": "video", "output": str(out_mp4), "bytes": size, "lufs": lufs, "qa_pass": ok}
    (out_dir / "qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def produce_pdf(order_id: str, input_pdf: Path, pages: str = "1", target: str = "vi", bilingual: str = "side-by-side") -> dict[str, Any]:
    """Translate PDF preserving layout via vi-translate and verify non-empty PDF output."""
    out_dir = _order_dir(order_id) / "pdf_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            _bin("vi-translate"), str(input_pdf),
            "--output-dir", str(out_dir),
            "--target-language", target,
            "--pages", pages,
            "--bilingual", bilingual,
            "--engine", "google",
            "--overwrite",
        ],
        check=True, timeout=300,
    )
    pdfs = sorted(p for p in out_dir.glob("*.pdf") if p.stat().st_size > 0)
    ok = len(pdfs) >= 1
    report = {"order": order_id, "kind": "pdf", "outputs": [str(p) for p in pdfs], "qa_pass": ok}
    (out_dir.parent / "qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> int:
    """CLI entrypoint for NeonForge Studio 1-command service production."""
    parser = argparse.ArgumentParser(description="NeonForge 1-command human service producer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_v = sub.add_parser("voice", help="Generate Vietnamese MP3 voiceover with LUFS QA")
    p_v.add_argument("--order", required=True)
    p_v.add_argument("--text-file", required=True, type=Path)
    p_v.add_argument("--voice", default="Hải Đăng")

    p_vid = sub.add_parser("video", help="Process video with optional auto-editor + SRT + LUFS QA")
    p_vid.add_argument("--order", required=True)
    p_vid.add_argument("--input", required=True, type=Path)
    p_vid.add_argument("--srt", type=Path, default=None)
    p_vid.add_argument("--cut-silence", action="store_true")

    p_p = sub.add_parser("pdf", help="Translate PDF preserving layout via vi-translate")
    p_p.add_argument("--order", required=True)
    p_p.add_argument("--input", required=True, type=Path)
    p_p.add_argument("--pages", default="1")
    p_p.add_argument("--target", default="vi")
    p_p.add_argument("--bilingual", default="side-by-side")

    args = parser.parse_args()
    if args.cmd == "voice":
        report = produce_voice(args.order, args.text_file, voice=args.voice)
    elif args.cmd == "video":
        report = produce_video(args.order, args.input, srt_path=args.srt, cut_silence=args.cut_silence)
    else:
        report = produce_pdf(args.order, args.input, pages=args.pages, target=args.target, bilingual=args.bilingual)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get("qa_pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
