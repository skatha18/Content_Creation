"""Dry-run one 3D DIY Reel preview. Does not publish.

python diy3d/make_preview.py bottle_planter
"""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
BLENDER = Path(r"D:\Agents\tools\blender-5.3.1-windows-x64\blender.exe")
PY = ROOT / ".venv" / "Scripts" / "python.exe"


def run(cmd):
    print(">", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def storyboard(folder: Path, total: float, fps: int):
    frames_dir = folder / "frames"
    count = max(1, round(total * fps))
    picks = [round(i * (count - 1) / 11) for i in range(12)]
    sheet = Image.new("RGB", (6 * 180, 2 * 320), (20, 20, 24))
    for i, frame in enumerate(picks):
        im = Image.open(frames_dir / f"{frame:04d}.jpg").convert("RGB")
        im.thumbnail((180, 320))
        sheet.paste(im, ((i % 6) * 180, (i // 6) * 320))
    dest = folder / "storyboard.jpg"
    sheet.save(dest, quality=90)
    print(dest)


def main():
    idea_id = sys.argv[1] if len(sys.argv) > 1 else "bottle_planter"
    bank = json.loads((ROOT / "diy3d" / "ideas.json").read_text(encoding="utf-8"))
    idea = next(i for i in bank["ideas"] if i["id"] == idea_id)
    if not idea.get("scene"):
        sys.exit(f"{idea_id} has no scene yet.")
    script = ROOT / "diy3d" / f"{idea_id}.json"
    out = ROOT / "output" / "diy3d" / idea_id
    run([str(PY), str(ROOT / "diy3d" / "narrate.py"), str(script)])
    run([str(BLENDER), "-b", "--python-exit-code", "1", "-P", str(ROOT / idea["scene"]), "--", str(out), "--samples", "16"])
    run([str(PY), str(ROOT / "diy3d" / "compose.py"), str(out)])
    timing = json.loads((out / "timing.json").read_text(encoding="utf-8"))
    storyboard(out, timing["total"], timing["fps"])
    post = {
        "niche": "DIY",
        "title": idea["title"],
        "thumb_offset": idea.get("thumb_offset", 2000),
        "caption": idea["caption"],
    }
    (out / "post.json").write_text(json.dumps(post, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Preview ready:", out / f"{idea_id}.mp4")
    print("Not published.")


if __name__ == "__main__":
    main()
