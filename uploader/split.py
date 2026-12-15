"""Split one phone clip that holds several takes into separate videos.

Two modes (env SPLIT_MODE):

  inspect  For each video in `편집 전` (or EDIT_SOURCE, a file or folder path),
           write contact sheets (one frame per second, time stamped) and a
           per-second motion/sound table to ./inspect/, so a person or Claude
           can see where one take ends and the next starts. Drive is not changed.

  split    SPLIT="IMG_1.MOV=0-12.5,14-31.2; IMG_2.MOV=3-20" cuts each listed
           file into parts (seconds, "-" alone or an empty end means "to the end"),
           uploads them to `편집 전` as IMG_1_p1.mp4, IMG_1_p2.mp4 ... and moves
           the original to `편집 전/나눈 원본`. The editing robot then edits the parts.

Environment: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN, DRIVE_FOLDER_ID,
SPLIT_MODE, SPLIT, EDIT_SOURCE, DRY_RUN.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

OUT = Path("inspect")


def parse_split(text: str) -> dict[str, list[tuple[float, float | None]]]:
    """'a.MOV=0-12.5,14-; b.MOV=3-20' -> {'a.MOV': [(0, 12.5), (14, None)], ...}"""
    plan: dict[str, list[tuple[float, float | None]]] = {}
    for item in text.replace("\n", ";").split(";"):
        if "=" not in item:
            continue
        name, ranges = item.split("=", 1)
        parts = []
        for r in ranges.split(","):
            r = r.strip()
            if not r:
                continue
            a, _, b = r.partition("-")
            parts.append((float(a or 0), float(b) if b.strip() else None))
        if parts:
            plan[name.strip()] = parts
    return plan


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def per_second(path: Path) -> list[tuple[int, float, float]]:
    """(second, mean pixel change, sound level dB) for each second of the clip."""
    w, h, fps = 72, 128, 5
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf",
                          f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    diff = np.r_[0, np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))]
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000",
                          "-f", "s16le", "-"], capture_output=True).stdout
    a = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    rows = []
    for s in range(int(np.ceil(len(fr) / fps))):
        m = float(diff[s * fps:(s + 1) * fps].mean()) if s * fps < len(diff) else 0.0
        seg = a[s * 8000:(s + 1) * 8000]
        db = float(20 * np.log10(np.sqrt((seg ** 2).mean()) + 1e-6)) if len(seg) else -120.0
        rows.append((s, m, db))
    return rows


def contact_sheets(path: Path, stem: str, every: float = 1.0, cols: int = 8, rows: int = 5) -> list[Path]:
    """Time-stamped grids of frames, one frame every `every` seconds."""
    OUT.mkdir(exist_ok=True)
    per = cols * rows
    dur = probe_duration(path)
    sheets = []
    for k, start in enumerate(np.arange(0, dur, every * per)):
        dst = OUT / f"{stem}_sheet{k + 1:02d}.jpg"
        vf = (f"fps=1/{every},scale=180:320:force_original_aspect_ratio=decrease,"
              f"pad=180:320:(ow-iw)/2:(oh-ih)/2,"
              f"drawtext=text='%{{pts\\:hms}}':x=4:y=4:fontsize=22:fontcolor=yellow:box=1:boxcolor=black@0.6,"
              f"tile={cols}x{rows}")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-t", f"{every * per:.2f}",
                        "-copyts", "-i", str(path), "-vf", vf, "-frames:v", "1", "-q:v", "4", str(dst)],
                       check=True)
        sheets.append(dst)
    return sheets


def cut(src: Path, dst: Path, a: float, b: float | None) -> None:
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-i", str(src)]
    if b is not None:
        cmd += ["-t", f"{b - a:.3f}"]
    cmd += ["-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-preset", "slow", "-crf", "16",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dst)]
    subprocess.run(cmd, check=True)


def main() -> int:
    from googleapiclient.http import MediaFileUpload

    from edit import find_child
    from upload import VIDEO_EXT, Video, done_folder, download, env, google_services, list_queue

    mode = env("SPLIT_MODE").lower()
    dry = env("DRY_RUN").lower() in {"1", "true", "yes"}
    root = env("DRIVE_FOLDER_ID")
    drive, _ = google_services()
    inbox = done_folder(drive, root, "편집 전")

    source = env("EDIT_SOURCE").strip().strip("/")
    if source:
        parent, parts = root, source.split("/")
        for part in parts[:-1]:
            parent = parent and find_child(drive, parent, part, folder=True)
        sub = parent and find_child(drive, parent, parts[-1], folder=True)
        fid = parent and not sub and find_child(drive, parent, parts[-1], folder=False)
        todo = list_queue(drive, sub) if sub else ([Video(fid, parts[-1], "")] if fid else [])
        src_folder = sub or parent
    else:
        todo, src_folder = list_queue(drive, inbox), inbox
    todo = [v for v in todo if Path(v.name).suffix.lower() in VIDEO_EXT]

    if mode == "inspect":
        OUT.mkdir(exist_ok=True)
        print(f"살펴볼 영상 {len(todo)}개")
        for v in todo:
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / f"in{Path(v.name).suffix.lower()}"
                download(drive, v.id, src)
                stem = Path(v.name).stem
                dur = probe_duration(src)
                sheets = contact_sheets(src, stem)
                rows = per_second(src)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
                                "-c:a", "libopus", "-b:a", "24k", str(OUT / f"{stem}_audio.ogg")], check=False)
                (OUT / f"{stem}_seconds.tsv").write_text(
                    "sec\tmotion\tsound_db\n" + "".join(f"{s}\t{m:.2f}\t{d:.1f}\n" for s, m, d in rows))
                print(f"{v.name}: {dur:.1f}초, 시트 {len(sheets)}장")
        return 0

    if mode == "split":
        plan = parse_split(env("SPLIT"))
        if not plan:
            print("SPLIT 이 비어 있어요. 예: IMG_1.MOV=0-12.5,14-31")
            return 1
        kept = done_folder(drive, inbox, "나눈 원본")
        by_name = {v.name: v for v in todo}
        failures = 0
        for name, ranges in plan.items():
            v = by_name.get(name)
            if not v:
                print(f"{name}: 못 찾았어요")
                failures += 1
                continue
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / f"in{Path(name).suffix.lower()}"
                download(drive, v.id, src)
                for i, (a, b) in enumerate(ranges, start=1):
                    dst = Path(tmp) / f"{Path(name).stem}_p{i}.mp4"
                    cut(src, dst, a, b)
                    print(f"{name}: {a:g}~{'끝' if b is None else f'{b:g}'}초 → 편집 전/{dst.name} "
                          f"({probe_duration(dst):.1f}초)")
                    if not dry:
                        drive.files().create(
                            body={"name": dst.name, "parents": [inbox]},
                            media_body=MediaFileUpload(str(dst), mimetype="video/mp4", resumable=True),
                            fields="id", supportsAllDrives=True,
                        ).execute(num_retries=5)
                    dst.unlink()
                if not dry:
                    drive.files().update(fileId=v.id, addParents=kept, removeParents=src_folder,
                                         supportsAllDrives=True).execute(num_retries=5)
        return 1 if failures else 0

    print("SPLIT_MODE 는 inspect 또는 split 이에요.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
