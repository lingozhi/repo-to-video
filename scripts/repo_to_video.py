#!/usr/bin/env python3
"""repo-to-video: Turn any codebase or README into a fast-cut 15s voiced launch MP4.

Zero external pip dependencies (Python 3.9+ stdlib only; uses ffmpeg if installed
to stitch and compress the final launch.mp4 under 5 MB for X & Product Hunt).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_API_BASE = "https://open.scenepond.ai/v1"
DEFAULT_VIDEO_MODEL = "scenepond-js/seedance-2.6-flash/text-to-video"

# Approximate live per-second reference rates (USD/s) for transparent --dry-run budgeting.
ESTIMATED_USD_PER_SEC: dict[tuple[str, str], float] = {
    ("scenepond-js/seedance-2.6-flash/text-to-video", "480p"): 0.0176,
    ("scenepond-js/seedance-2.6-flash/text-to-video", "720p"): 0.0265,
    ("scenepond-js/seedance-2.6-flash/text-to-video", "1080p"): 0.0589,
    ("scenepond-ks/kling-v4.5-preview/text-to-video", "480p"): 0.0176,
    ("scenepond-ks/kling-v4.5-preview/text-to-video", "720p"): 0.0353,
    ("scenepond-ns/muse-video-2.0/text-to-video", "480p"): 0.0096,
    ("scenepond-ns/muse-video-2.0/text-to-video", "720p"): 0.0192,
}


@dataclass(frozen=True)
class RepoMetadata:
    name: str
    tagline: str
    highlights: list[str]
    install_command: str
    source_files: list[str]


def _clean_markdown_line(raw: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", raw)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[`*_~>#]+", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_repo_metadata(repo_dir: Path) -> RepoMetadata:
    """Extracts project name, tagline, top 3 highlights, and install command from a repo."""
    repo_dir = repo_dir.resolve()
    source_files: list[str] = []
    name = repo_dir.name
    tagline = ""
    highlights: list[str] = []
    install_cmd = ""

    pkg_json = repo_dir / "package.json"
    if pkg_json.is_file():
        try:
            pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
            source_files.append("package.json")
            if isinstance(pkg.get("name"), str) and pkg["name"].strip():
                name = pkg["name"].strip()
            if isinstance(pkg.get("description"), str) and pkg["description"].strip():
                tagline = pkg["description"].strip()
            bin_field = pkg.get("bin")
            if isinstance(bin_field, dict) and bin_field:
                first_bin = next(iter(bin_field.keys()))
                install_cmd = f"npx {first_bin}"
            elif isinstance(pkg.get("name"), str):
                install_cmd = f"npm install {pkg['name']}"
        except (OSError, json.JSONDecodeError):
            pass

    pyproject = repo_dir / "pyproject.toml"
    if pyproject.is_file():
        try:
            raw_toml = pyproject.read_text(encoding="utf-8")
            source_files.append("pyproject.toml")
            m_name = re.search(r'^\s*name\s*=\s*"([^"]+)"', raw_toml, re.MULTILINE)
            m_desc = re.search(r'^\s*description\s*=\s*"([^"]+)"', raw_toml, re.MULTILINE)
            if m_name and name == repo_dir.name:
                name = m_name.group(1).strip()
            if m_desc and not tagline:
                tagline = m_desc.group(1).strip()
            if not install_cmd and m_name:
                install_cmd = f"uvx {m_name.group(1).strip()}"
        except OSError:
            pass

    readme_candidates = ["README.md", "readme.md", "README.MD", "SKILL.md"]
    readme_text = ""
    for candidate in readme_candidates:
        p = repo_dir / candidate
        if p.is_file():
            try:
                readme_text = p.read_text(encoding="utf-8", errors="replace")
                source_files.append(candidate)
                break
            except OSError:
                continue

    if readme_text:
        in_code_block = False
        code_lines: list[str] = []
        paragraphs: list[str] = []
        bullets: list[str] = []

        for raw_line in readme_text.splitlines():
            stripped = raw_line.strip()
            if stripped.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                if stripped and not stripped.startswith("#"):
                    code_lines.append(stripped)
                continue
            if not stripped or stripped.startswith("![") or stripped.startswith("[!["):
                continue
            if stripped.startswith("# "):
                h1 = _clean_markdown_line(stripped[2:])
                if h1 and name == repo_dir.name:
                    name = h1.split("—")[0].split(" - ")[0].strip()[:48] or name
                continue
            if stripped.startswith(("- ", "* ")) and len(stripped) > 12:
                cleaned_bullet = _clean_markdown_line(stripped[2:])
                if len(cleaned_bullet) >= 15:
                    bullets.append(cleaned_bullet[:120])
                continue
            if not stripped.startswith("#") and not stripped.startswith("|") and not stripped.startswith("---"):
                cleaned_p = _clean_markdown_line(stripped)
                if len(cleaned_p) >= 24:
                    paragraphs.append(cleaned_p)

        if not tagline and paragraphs:
            tagline = paragraphs[0][:160]
        highlights = bullets[:3]
        if not install_cmd:
            for cl in code_lines:
                if any(cl.startswith(prefix) for prefix in ("npx ", "npm ", "uvx ", "pip ", "bun ", "brew ", "cargo ", "go install ")):
                    install_cmd = cl[:80]
                    break

    if not tagline:
        tagline = f"{name} streamlines developer workflows with fast, deterministic automation."
    while len(highlights) < 3:
        defaults = [
            "Zero-friction CLI setup with instant dry-run validation",
            "Deterministic JSON output designed for modern coding agents",
            "Production-ready pipeline that ships results in seconds",
        ]
        highlights.append(defaults[len(highlights)])
    if not install_cmd:
        install_cmd = f"git clone {name}"

    return RepoMetadata(
        name=name,
        tagline=tagline,
        highlights=highlights[:3],
        install_command=install_cmd,
        source_files=source_files,
    )


def build_fast_cut_storyboard(
    meta: RepoMetadata,
    *,
    model: str = DEFAULT_VIDEO_MODEL,
    aspect_ratio: str = "16:9",
    resolution: str = "720p",
) -> dict[str, Any]:
    """Builds a 3x5s (15s total) sub-2s fast-cut voiced Product Hunt / X launch storyboard."""
    short_name = meta.name.split("/")[-1][:32]
    clean_tagline = meta.tagline.rstrip(".")[:110]
    h1, h2, h3 = [h.rstrip(".")[:85] for h in meta.highlights[:3]]
    cmd = meta.install_command[:56]

    shots = [
        {
            "shot_index": 1,
            "id": "01_pain_hook",
            "duration_sec": 5,
            "beat_cadence": "0-1.5s / 1.5-3.2s / 3.2-5.0s (3 hard cuts in 5s)",
            "spoken_line": f"Stop wasting hours wiring manual boilerplate—meet {short_name}.",
            "request": {
                "model": model,
                "parameters": {
                    "prompt": (
                        f"Fast-paced modern tech product launch teaser in crisp {aspect_ratio} cinema lighting, zero slow motion, 3 hard cuts inside 5 seconds:\n"
                        f"01 (0-1.5s): Tight macro snap-zoom onto a glowing dark-mode developer terminal overflowing with red warning logs, crisp mechanical keystroke foley;\n"
                        f"02 (1.5-3.2s): Hard cut on motion to a sharp confident engineer in a dark studio turning toward camera with syllable-accurate lip-sync: \"Stop wasting hours wiring manual boilerplate—meet {short_name}.\";\n"
                        f"03 (3.2-5.0s): Whip-pan to a sleek obsidian glass holographic card displaying '{short_name}' igniting with electric cyan rim light and a clean sub-bass drop."
                    ),
                    "aspect_ratio": aspect_ratio,
                    "resolution": resolution,
                    "duration": 5,
                    "generate_audio": True,
                },
            },
        },
        {
            "shot_index": 2,
            "id": "02_product_mechanism",
            "duration_sec": 5,
            "beat_cadence": "0-1.6s / 1.6-3.3s / 3.3-5.0s (3 hard cuts in 5s)",
            "spoken_line": f"Run one command and ship cleanly in seconds.",
            "request": {
                "model": model,
                "parameters": {
                    "prompt": (
                        f"High-contrast developer product showcase in {aspect_ratio}, razor-sharp UI motion graphics, 3 rapid sub-2-second cuts:\n"
                        f"01 (0-1.6s): Macro tracking shot across a minimalist terminal executing '{cmd}' as emerald status checkmarks cascade down the screen ({h1});\n"
                        f"02 (1.6-3.3s): Hard cut to a dynamic 3D architecture pipeline snapping modular blocks together at high speed ({h2}) while a crisp voiceover states: \"Run one command and ship cleanly in seconds.\";\n"
                        f"03 (3.3-5.0s): Fast push-in on live telemetry meters hitting 100% completion ({h3}) with tactile synth click and whoosh foley."
                    ),
                    "aspect_ratio": aspect_ratio,
                    "resolution": resolution,
                    "duration": 5,
                    "generate_audio": True,
                },
            },
        },
        {
            "shot_index": 3,
            "id": "03_proof_and_cta",
            "duration_sec": 5,
            "beat_cadence": "0-1.7s / 1.7-3.4s / 3.4-5.0s (3 hard cuts in 5s)",
            "spoken_line": f"Try {short_name} today—open source and ready right now.",
            "request": {
                "model": model,
                "parameters": {
                    "prompt": (
                        f"Punchy Product Hunt and X launch finale in {aspect_ratio}, studio rim lighting, 3 rapid beats:\n"
                        f"01 (0-1.7s): Split-second hero reveal of finished output artifacts rendering smoothly across laptop and mobile screens ({clean_tagline});\n"
                        f"02 (1.7-3.4s): Hard cut to the engineer smiling subtly at camera with clear lip-sync: \"Try {short_name} today—open source and ready right now.\";\n"
                        f"03 (3.4-5.0s): Clean center-framed dark-mode launch card displaying '{cmd}' with subtle caustic light sweep and crisp concluding chime."
                    ),
                    "aspect_ratio": aspect_ratio,
                    "resolution": resolution,
                    "duration": 5,
                    "generate_audio": True,
                },
            },
        },
    ]

    rate = ESTIMATED_USD_PER_SEC.get((model, resolution.lower()), 0.0265)
    total_seconds = sum(int(s["duration_sec"]) for s in shots)
    est_usd = round(total_seconds * rate, 4)

    return {
        "tool": "repo-to-video",
        "version": "0.1.0",
        "project": {
            "name": meta.name,
            "tagline": meta.tagline,
            "highlights": meta.highlights,
            "install_command": meta.install_command,
            "source_files": meta.source_files,
        },
        "video_spec": {
            "total_duration_sec": total_seconds,
            "shot_count": len(shots),
            "aspect_ratio": aspect_ratio,
            "resolution": resolution,
            "model": model,
            "max_output_size_mb": 5.0,
            "estimated_total_cost_usd": est_usd,
        },
        "shots": shots,
    }


def resolve_api_key(explicit_key: str = "") -> str:
    if explicit_key.strip():
        return explicit_key.strip()
    env_key = os.environ.get("SCENEPOND_API_KEY", "").strip()
    if env_key:
        return env_key
    cred_path = Path.home() / ".config" / "scenepond" / "credentials.json"
    if cred_path.is_file():
        try:
            data = json.loads(cred_path.read_text(encoding="utf-8"))
            for field in ("api_key", "apiKey", "token"):
                val = data.get(field)
                if isinstance(val, str) and val.strip():
                    return val.strip()
        except (OSError, json.JSONDecodeError):
            pass
    return ""


def _http_json(
    method: str,
    url: str,
    *,
    api_key: str,
    payload: dict[str, Any] | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: float = 45.0,
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": "repo-to-video/0.1.0",
    }
    if extra_headers:
        headers.update(extra_headers)
    body_bytes: bytes | None = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body_bytes = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=body_bytes, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"HTTP {exc.code} on {method} {url}: {err_body}") from exc


def _extract_video_url(task_obj: dict[str, Any]) -> str:
    artifacts = task_obj.get("artifacts")
    if isinstance(artifacts, list):
        for art in artifacts:
            if isinstance(art, dict):
                url = art.get("url") or art.get("content_url")
                mime = str(art.get("mime_type") or "")
                if isinstance(url, str) and (mime.startswith("video/") or ".mp4" in url or "/artifacts/" in url):
                    return url
    output = task_obj.get("output")
    if isinstance(output, dict):
        for key in ("video_url", "url"):
            if isinstance(output.get(key), str):
                return output[key]
    return ""


def _download_binary(url: str, dest: Path, api_key: str) -> Path:
    headers = {"User-Agent": "repo-to-video/0.1.0"}
    if url.startswith("https://open.scenepond.ai/") or url.startswith("https://api.scenepond.ai/"):
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=120.0) as resp:
        dest.write_bytes(resp.read())
    return dest


def stitch_and_compress_mp4(clip_paths: list[Path], out_path: Path, max_bytes: int = 4_800_000) -> dict[str, Any]:
    """Stitches shot MP4s into a single H.264 (yuv420p) + AAC (+faststart) <5MB launch.mp4."""
    ffmpeg_bin = shutil.which("ffmpeg")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not ffmpeg_bin:
        if len(clip_paths) == 1:
            shutil.copyfile(clip_paths[0], out_path)
        return {
            "stitched": len(clip_paths) == 1,
            "ffmpeg_available": False,
            "output_path": str(out_path),
            "shot_files": [str(p) for p in clip_paths],
        }

    with tempfile.TemporaryDirectory(prefix="repo_to_video_") as tmp:
        tmp_dir = Path(tmp)
        normalized: list[Path] = []
        for idx, clip in enumerate(clip_paths):
            norm = tmp_dir / f"norm_{idx:02d}.mp4"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-i",
                    str(clip),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "fast",
                    "-crf",
                    "24",
                    "-pix_fmt",
                    "yuv420p",
                    "-r",
                    "24",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    str(norm),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            normalized.append(norm)

        concat_list = tmp_dir / "concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in normalized) + "\n",
            encoding="utf-8",
        )

        for crf in (24, 28, 31):
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_list),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    str(crf),
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "96k",
                    str(out_path),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            if out_path.stat().st_size <= max_bytes:
                break

    return {
        "stitched": True,
        "ffmpeg_available": True,
        "output_path": str(out_path),
        "size_bytes": out_path.stat().st_size,
        "under_5mb": out_path.stat().st_size < 5_000_000,
    }


def render_storyboard(
    storyboard: dict[str, Any],
    *,
    api_key: str,
    api_base: str,
    out_path: Path,
    poll_interval_sec: float = 4.0,
    timeout_sec: float = 600.0,
) -> dict[str, Any]:
    base = api_base.rstrip("/")
    shots = storyboard.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("Storyboard contains no shots to render.")

    submitted: list[dict[str, Any]] = []
    for shot in shots:
        req_body = shot["request"]
        idem_seed = json.dumps(req_body, sort_keys=True).encode("utf-8")
        idem_key = "rtv-" + hashlib.sha256(idem_seed).hexdigest()[:28]
        print(f"[repo-to-video] Submitting shot {shot['id']} ({req_body['model']})...", file=sys.stderr)
        created = _http_json(
            "POST",
            f"{base}/tasks",
            api_key=api_key,
            payload=req_body,
            extra_headers={"Idempotency-Key": idem_key},
        )
        task_id = str(created.get("id") or created.get("task_id") or "")
        if not task_id:
            raise RuntimeError(f"Task creation response missing task_id: {created}")
        submitted.append({"shot_id": shot["id"], "task_id": task_id, "status": created.get("status", "queued")})

    deadline = time.monotonic() + timeout_sec
    clip_dir = out_path.parent / (out_path.stem + "_shots")
    clip_dir.mkdir(parents=True, exist_ok=True)
    downloaded_clips: list[Path] = []

    for item in submitted:
        tid = item["task_id"]
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError(
                    f"Timed out waiting for {tid}. Resume polling for free via GET {base}/tasks/{tid} (do NOT re-submit)."
                )
            state = _http_json("GET", f"{base}/tasks/{tid}", api_key=api_key)
            status = str(state.get("status") or "")
            if status == "succeeded":
                video_url = _extract_video_url(state)
                if not video_url:
                    raise RuntimeError(f"Task {tid} succeeded without a video artifact URL.")
                if video_url.startswith("/"):
                    origin = base[:-3] if base.endswith("/v1") else base
                    video_url = origin + video_url
                clip_file = clip_dir / f"{item['shot_id']}_{tid}.mp4"
                _download_binary(video_url, clip_file, api_key)
                downloaded_clips.append(clip_file)
                item["status"] = "succeeded"
                item["clip_path"] = str(clip_file)
                print(f"[repo-to-video] Shot {item['shot_id']} ready -> {clip_file}", file=sys.stderr)
                break
            if status in ("failed", "cancelled", "canceled"):
                err = state.get("error") or {}
                raise RuntimeError(f"Task {tid} ended with status={status}: {err}")
            time.sleep(poll_interval_sec)

    stitch_info = stitch_and_compress_mp4(downloaded_clips, out_path)
    return {
        "status": "succeeded",
        "tasks": submitted,
        "delivery": stitch_info,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repo-to-video",
        description="Turn any local Git repo or README into a fast-cut 15s voiced Product Hunt & X launch MP4.",
    )
    parser.add_argument("repo", nargs="?", default=".", help="Path to target repository directory (default: .)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Offline $0 mode: extract repo metadata and print the 3x5s fast-cut JSON storyboard & cost estimate without calling any API.",
    )
    parser.add_argument("--storyboard", default="", help="Optional path to a customized storyboard JSON file to render.")
    parser.add_argument("--model", default=DEFAULT_VIDEO_MODEL, help=f"Video task model ID (default: {DEFAULT_VIDEO_MODEL})")
    parser.add_argument("--aspect-ratio", default="16:9", choices=["16:9", "9:16", "1:1"], help="Output aspect ratio (16:9 for Product Hunt/README, 9:16 for X/Shorts).")
    parser.add_argument("--resolution", default="720p", choices=["480p", "720p", "1080p"], help="Render resolution tier (default: 720p).")
    parser.add_argument("--out", default="./launch.mp4", help="Output MP4 path (default: ./launch.mp4).")
    parser.add_argument("--save-storyboard", default="", help="Optional file path to save the generated storyboard JSON.")
    parser.add_argument("--api-key", default="", help="Optional SCENEPOND_API_KEY override.")
    parser.add_argument("--api-base", default=os.environ.get("SCENEPOND_BASE_URL", DEFAULT_API_BASE), help="API base URL (default: https://open.scenepond.ai/v1).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    if args.storyboard:
        storyboard = json.loads(Path(args.storyboard).read_text(encoding="utf-8"))
    else:
        meta = extract_repo_metadata(Path(args.repo))
        storyboard = build_fast_cut_storyboard(
            meta,
            model=args.model,
            aspect_ratio=args.aspect_ratio,
            resolution=args.resolution,
        )

    if args.save_storyboard:
        sb_path = Path(args.save_storyboard)
        sb_path.parent.mkdir(parents=True, exist_ok=True)
        sb_path.write_text(json.dumps(storyboard, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.dry_run:
        print(json.dumps({"dry_run": True, "charged_usd": 0, "storyboard": storyboard}, indent=2, ensure_ascii=False))
        return 0

    api_key = resolve_api_key(args.api_key)
    if not api_key:
        print(
            "Missing API key. Preview offline for $0 with `--dry-run`, or authenticate via `npx -y scenepond auth login` / `export SCENEPOND_API_KEY=sk-...` (https://open.scenepond.ai?utm_source=github&utm_medium=repo_to_video&utm_campaign=cli).",
            file=sys.stderr,
        )
        return 2

    result = render_storyboard(
        storyboard,
        api_key=api_key,
        api_base=args.api_base,
        out_path=Path(args.out),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
