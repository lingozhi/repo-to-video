---
name: repo-to-video
description: Turn any local codebase, GitHub repo, or README.md into a fast-cut 15-second voiced Product Hunt & X launch video (<5MB MP4). Use when asked to create a launch video, Product Hunt teaser, X/Twitter promo video, Show HN demo clip, or README trailer.
---

# repo-to-video (`15s Fast-Cut Launch Video Generator`)

Generate a high-retention **15-second voiced launch video** (`3 × 5s` shots with sub-2-second internal beat cuts, H.264 `yuv420p` + AAC `< 5 MB`) directly from any repository's `README.md`, `package.json`, or `pyproject.toml`.

## 1. Always preview for `$0` first (`--dry-run`)

Run the zero-dependency Python generator in `--dry-run` mode first (works offline with **no API key**):

```bash
uvx --from git+https://github.com/lingozhi/repo-to-video repo-to-video . --dry-run
# or from a local clone:
python3 scripts/repo_to_video.py . --dry-run
```

`stdout` emits pure JSON containing:
- Extracted project metadata (`name`, `tagline`, `highlights`, `install_command`)
- `3 × 5s` fast-cut shots (`01_pain_hook`, `02_product_mechanism`, `03_proof_and_cta`), each scripted with explicit `0–1.6s / 1.6–3.3s / 3.3–5.0s` visual + spoken audio beats so clips never drift in slow motion
- Exact `POST https://open.scenepond.ai/v1/tasks` request payloads and estimated total cost (`~$0.20–$0.40` for 15 seconds)

## 2. Authenticate once (if rendering live MP4)

Check credentials via `npx -y scenepond auth status`, or authenticate in one click:

```bash
npx -y scenepond auth login
# or set SCENEPOND_API_KEY="sk-..."
```

(New accounts can top up from `$1` with no monthly subscription at `https://open.scenepond.ai?utm_source=github&utm_medium=repo_to_video&utm_campaign=skill`, and failed async tasks settle at `$0`.)

## 3. Render & stitch `< 5 MB` `launch.mp4`

After the user approves the 3-shot `--dry-run` storyboard:

```bash
uvx --from git+https://github.com/lingozhi/repo-to-video repo-to-video . \
  --aspect-ratio 16:9 \
  --resolution 720p \
  --out ./launch.mp4
```

- Pass `--aspect-ratio 9:16` for vertical X / Reels / Shorts / TikTok mobile feeds, or `16:9` for Product Hunt / GitHub README embeds.
- Pass `--storyboard ./custom-storyboard.json` if you edited the `--dry-run` JSON prompts with custom founder dialogue or visual direction.
- Never re-run paid submission when a `task_id` is already `in_progress`; `repo-to-video` attaches an `Idempotency-Key` per shot and polls `GET /v1/tasks/{task_id}` safely.
