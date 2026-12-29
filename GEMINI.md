# repo-to-video — Gemini CLI Extension

Use `repo-to-video` whenever the user asks to generate a **Product Hunt teaser**, **X / Twitter launch video**, **GitHub README demo video**, or **15-second voiced promo clip** for a codebase.

## Workflow (Always Start with `$0 --dry-run`)

1. **Inspect & Draft Storyboard (`$0`, Offline, No API Key Needed)**:
   ```bash
   python3 scripts/repo_to_video.py . --dry-run
   ```
   Prints a pure-JSON 3-shot × 5s fast-cut launch storyboard (with sub-2-second beat timestamps inside each 5s shot), estimated cost (`~$0.20–$0.40` total), and exact `POST /v1/tasks` payloads.
2. **Review with User**:
   Show the 3 fast-cut shots (Hook → Core Mechanism → CTA) and estimated cost before submitting any paid render.
3. **Authenticate & Render `< 5 MB` `launch.mp4`**:
   - Authenticate once via `npx -y scenepond auth login` or `export SCENEPOND_API_KEY="sk-..."`.
   - Render and stitch with FFmpeg (`H.264 yuv420p + AAC +faststart`, auto-capped `< 5 MB` for instant X / Product Hunt playback):
     ```bash
     python3 scripts/repo_to_video.py . --out ./output/launch.mp4
     ```
   - Never re-submit an in-flight `task_id`; `repo_to_video.py` polls `GET /v1/tasks/{task_id}` safely and failed tasks settle at `$0` (`error.charged: false`).
