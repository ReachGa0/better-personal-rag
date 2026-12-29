# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exercise the JSON write API in a disposable library using only Python."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "bpr.py"
PYTHON = [sys.executable, "-I", "-B", "-X", "utf8"]


def main():
    with tempfile.TemporaryDirectory(prefix="bpr-example-") as folder:
        base = Path(folder).resolve()
        project = base / "example-input"
        project.mkdir()
        command = [*PYTHON, CLI, "--home", base / "local", "--library", base / "library"]

        def call(*args):
            return json.loads(subprocess.check_output([*command, *args]))

        call("init")
        # Run only our own fixture. Never execute retrieved examples automatically.
        sample = project / "numbered.py"
        sample.write_text(
            'frames = ["frame_10", "frame_2"]\n'
            'order = sorted(frames, key=lambda x: int(x.rsplit("_", 1)[1]))\n'
            'assert order == ["frame_2", "frame_10"]\n'
            'print("Verified order:", *order)\n',
            encoding="utf8",
        )
        proof = subprocess.check_output([*PYTHON, sample]).decode().strip()
        (project / "result.txt").write_text(proof + "\n", encoding="utf8")
        draft = {
            "project": "SampleFrames",
            "topic": "frame ordering",
            "title": "Order exported frames by number",
            "title_en": "Sort numbered frames by a numeric suffix",
            "summary_en": "Sorting the numeric suffix puts frame_2 before frame_10 in an export.",
            "revision": "demo-1",
            "applies": "Names ending in an underscore and an integer.",
            "steps": [
                "Split at the last underscore.",
                "Convert the suffix to an integer before sorting.",
            ],
            "level": "软件测试",
            "observed": proof,
            "limits": "Only two extensionless frame names tested.",
            "event_at": None,
            "time_basis": "No timestamp in the test output.",
            "expected_version": 0,
            "proof": [{"file": "result.txt", "first": 1, "last": 1}],
            "example": {
                "file": "numbered.py",
                "first": 1,
                "last": 4,
                "usage": "Run with Python 3.",
            },
        }
        path = base / "draft.json"
        path.write_text(json.dumps(draft, ensure_ascii=False), encoding="utf8")
        args = [path, "--root", project]
        preview = call("preview", *args)
        # These files are known, synthetic inputs. Review every file and its
        # retention permissions before saving material from a real project.
        assert preview["state"] == "preview" and len(preview["files"]) == 3
        assert proof + "\n" in preview["files"].values()
        saved = call("save", *args, "--token", preview["token"])
        match = call("recall", "numeric suffix", "--mode", "literal")[0]
        record = call("show", match["id"], "--evidence")
        assert saved["id"] == preview["id"] == record["id"]
        assert record["speaker"] == "Agent" and len(record["attachments"]) == 2
        assert not call("recall", "--speaker", "user")
        print(proof)
        print(saved["state"], record["id"], "speaker:", record["speaker"])
        print("Read back the source and the example. No user decision was created.")


if __name__ == "__main__":
    main()
