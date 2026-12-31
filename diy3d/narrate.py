"""Generate per-line narration and a timing file for a 3D DIY video."""
import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path

import edge_tts
import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
VOICE = "en-US-ChristopherNeural"


def duration(p):
    e = subprocess.run([FF, "-i", str(p)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", e).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def main(script):
    script = Path(script)
    spec = json.loads(script.read_text(encoding="utf-8"))
    out = Path("output/diy3d") / script.stem
    out.mkdir(parents=True, exist_ok=True)
    t, parts = 0.0, []
    for i, beat in enumerate(spec["beats"]):
        mp3, wav = out / f"b{i}.mp3", out / f"b{i}.wav"
        for attempt in range(4):
            try:
                asyncio.run(edge_tts.Communicate(beat["say"], VOICE, rate="+8%").save(str(mp3)))
                break
            except Exception:
                if attempt == 3:
                    raise
        trim = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse"
        subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(mp3), "-af", trim, "-ar", "44100", "-ac", "2", str(wav)], check=True)
        speech = duration(wav)
        length = round((speech + beat.get("hold", 0.35)) * spec["fps"]) / spec["fps"]
        padded = out / f"p{i}.wav"
        subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(wav), "-af", f"apad=whole_dur={length}", "-t", str(length), str(padded)], check=True)
        beat.update(start=round(t, 4), speech=speech, length=length)
        t += length
        parts.append(padded)
    (out / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in parts))
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-i", str(out / "list.txt"), "-c", "copy", str(out / "voice.wav")], check=True)
    spec["total"] = round(t, 4)
    (out / "timing.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    for b in spec["beats"]:
        print(f"{b['id']:8} {b['start']:6.2f} +{b['length']:.2f}")
    print("total", spec["total"])


if __name__ == "__main__":
    main(sys.argv[1])
