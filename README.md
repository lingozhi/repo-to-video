# repo-to-video

Turn any local Git repository or `README.md` into a **fast-cut 15-second voiced Product Hunt & X launch video** (`< 5 MB` `launch.mp4`) — directly from **Claude Code**, **Google Gemini CLI**, **OpenAI Codex**, **Cursor**, or your terminal.

- **`$0` Offline `--dry-run` First**: Extracts your project name, value proposition, top 3 capabilities, and CLI install command from `README.md` / `package.json` / `pyproject.toml`, then outputs a pure-JSON **3 × 5s sub-2-second fast-cut storyboard** + exact cost estimate (`~$0.26–$0.40` total) with **no API key required**.
- **Anti-Slop Fast-Cut Pacing**: Every 5-second shot is scripted into 3 explicit `~1.6s` visual + spoken audio beats (`01 (0–1.6s)` → `02 (1.6–3.3s)` → `03 (3.3–5.0s)`) with native lip-sync voiceover and UI/terminal foley — eliminating slow-motion AI drift.
- **Social-Ready `< 5 MB` Delivery**: Automatically normalizes and stitches all 3 shots via `ffmpeg` (`H.264 yuv420p + AAC +faststart`, auto-CRF capped `< 5 MB`) for instant inline playback on X, Product Hunt, Show HN, and GitHub READMEs.
- **Zero Python Dependencies**: Pure Python 3.9+ standard library (`urllib`, `json`, `subprocess`).
- **1-Click Browser Studio Preview**: [Test Seedance 2.6 Lip-Sync Online (`$0.0265/s`)](https://open.scenepond.ai/en/studio?mode=videos&model=scenepond-js%2Fseedance-2.6-flash%2Ftext-to-video&remix=1&clip=seedance-dialogue&utm_source=github&utm_medium=readme&utm_campaign=repo_to_video) · [CLI & API Key (`$1` Non-Expiring Start)](https://open.scenepond.ai/en/cli?utm_source=github&utm_medium=readme&utm_campaign=repo_to_video)

---

## Quickstart (30 Seconds, `$0` Offline Preview)

### Option A — Run instantly via `uvx` (zero clone)

```bash
uvx --from git+https://github.com/lingozhi/repo-to-video repo-to-video . --dry-run
```

### Option B — Install as an Agent Skill (Claude Code, Codex, Cursor, Windsurf, OpenCode)

```bash
npx -y skills add lingozhi/repo-to-video
```

Or in **Claude Code Plugin Marketplace** / **Google Gemini CLI**:

```bash
# Claude Code interactive session:
/plugin marketplace add lingozhi/repo-to-video

# Google Gemini CLI:
gemini extensions install https://github.com/lingozhi/repo-to-video
```

Then ask your coding agent:
> *"Draft a 15-second 16:9 launch video storyboard for this repo in `--dry-run` mode and show me the 3 shots."*

---

## Render a Live Voiced `launch.mp4`

1. **Authenticate once** (pay-per-second via [Scenepond `/v1/tasks`](https://open.scenepond.ai/en/cli?utm_source=github&utm_medium=readme&utm_campaign=repo_to_video) — starts from `$1` top-up, no monthly subscription, `$0` charged if an async task fails):
   ```bash
   npx -y scenepond auth login
   # or set: export SCENEPOND_API_KEY="sk-..."
   ```
2. **Render & stitch `< 5 MB` MP4**:
   ```bash
   # 16:9 landscape for Product Hunt, Show HN & GitHub READMEs (~$0.39 total at 720p, ~$0.26 at 480p):
   uvx --from git+https://github.com/lingozhi/repo-to-video repo-to-video . \
     --aspect-ratio 16:9 \
     --resolution 720p \
     --out ./launch.mp4

   # 9:16 vertical for X mobile feeds, Shorts & Reels:
   uvx --from git+https://github.com/lingozhi/repo-to-video repo-to-video . \
     --aspect-ratio 9:16 \
     --resolution 480p \
     --out ./launch-vertical.mp4
   ```

### Customizing the Storyboard Before Rendering

Save the `$0` storyboard to disk, tweak any spoken line or camera beat, and pass `--storyboard`:

```bash
python3 scripts/repo_to_video.py . --dry-run --save-storyboard ./storyboard.json
# Edit ./storyboard.json, then render:
python3 scripts/repo_to_video.py --storyboard ./storyboard.json --out ./launch.mp4
```

---

## Supported Video Models (`--model`)

| Model ID | Best For | Est. 15s Total Cost |
| :--- | :--- | :--- |
| `scenepond-js/seedance-2.6-flash/text-to-video` *(default)* | Crisp fast-cut UI/studio motion + native spoken English/Chinese voice | `~$0.26` (480p) / `~$0.40` (720p) |
| `scenepond-ks/kling-v4.5-preview/text-to-video` | High-contrast 10-beat action choreography & mechanical foley | `~$0.26` (480p) / `~$0.53` (720p) |
| `scenepond-js/seedance-2.0-mini/text-to-video` | Silent motion storyboard drafts (`$0.0132/s`, ~75s per `$1`) | `~$0.20` (480p) |
| `scenepond-ns/muse-video-2/text-to-video` | Ultra-low-cost silent/ambient B-roll storyboard drafts | `~$0.14` (480p) / `~$0.29` (720p) |

---

## Development & Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

[MIT](./LICENSE)
