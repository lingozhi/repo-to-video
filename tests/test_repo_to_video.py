from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.repo_to_video import (
    DEFAULT_VIDEO_MODEL,
    build_fast_cut_storyboard,
    extract_repo_metadata,
    main,
)


class RepoToVideoTest(unittest.TestCase):
    def test_extracts_package_json_and_readme_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(
                json.dumps(
                    {
                        "name": "turbo-indexer",
                        "description": "Zero-config vector indexing CLI for local monorepos.",
                        "bin": {"turbo-indexer": "./bin/cli.js"},
                    }
                ),
                encoding="utf-8",
            )
            (root / "README.md").write_text(
                "# Turbo Indexer\n\n"
                "Index 50,000 TypeScript files in under two seconds.\n\n"
                "- Incremental AST chunking with SHA-256 cache\n"
                "- Pure JSON stdout ready for Claude Code and Cursor\n"
                "- Zero background daemon or Docker container required\n",
                encoding="utf-8",
            )
            meta = extract_repo_metadata(root)
            self.assertEqual(meta.name, "turbo-indexer")
            self.assertIn("Zero-config vector indexing CLI", meta.tagline)
            self.assertEqual(meta.install_command, "npx turbo-indexer")
            self.assertEqual(len(meta.highlights), 3)
            self.assertIn("Incremental AST chunking", meta.highlights[0])

    def test_builds_15s_sub_2s_fast_cut_voiced_storyboard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "# FastQueue\n\nLightweight SQLite job queue for Go and Python services.\n\n"
                "```bash\nuvx fastqueue init\n```\n",
                encoding="utf-8",
            )
            meta = extract_repo_metadata(root)
            sb = build_fast_cut_storyboard(meta, aspect_ratio="9:16", resolution="480p")
            self.assertEqual(sb["video_spec"]["total_duration_sec"], 15)
            self.assertEqual(sb["video_spec"]["shot_count"], 3)
            self.assertLess(sb["video_spec"]["estimated_total_cost_usd"], 0.35)
            for shot in sb["shots"]:
                params = shot["request"]["parameters"]
                self.assertEqual(shot["request"]["model"], DEFAULT_VIDEO_MODEL)
                self.assertEqual(params["aspect_ratio"], "9:16")
                self.assertEqual(params["resolution"], "480p")
                self.assertEqual(params["duration"], 5)
                self.assertTrue(params["generate_audio"])
                self.assertIn("01 (0-", params["prompt"])
                self.assertIn("02 (", params["prompt"])
                self.assertIn("03 (", params["prompt"])

    def test_cli_dry_run_succeeds_offline_with_zero_api_key(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        proc = subprocess.run(
            [sys.executable, str(repo_root / "scripts" / "repo_to_video.py"), str(repo_root), "--dry-run"],
            capture_output=True,
            text=True,
            env={"PATH": ""},
            check=True,
        )
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["charged_usd"], 0)
        self.assertEqual(len(payload["storyboard"]["shots"]), 3)

    def test_cli_live_mode_without_key_exits_cleanly_with_code_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"HOME": tmp, "SCENEPOND_API_KEY": ""}, clear=False):
                code = main([tmp, "--api-key", ""])
                self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
