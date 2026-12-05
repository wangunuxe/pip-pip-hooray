"""Assemble the demo video: clips/S*.mp4 (silent screen recordings) + audio/S*.mp3 + captions -> out/demo.mp4.
Usage: python3 render.py values.json   (run tts.py first; spoken values in words, *_num for captions)"""
import json, os, subprocess, sys
from narration import SEGMENTS
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
LEAD, TAIL = 0.3, 0.7
# (fraction of shot where the caption starts, text). Each caption shows until the next one.
CAPTIONS = {
 "S1": [(0, "01 · What should DevRel act on this week?")],
 "S2": [(0, "02 · Mistral Large 4 plan → 6 agent steps"), (0.6, "PyPI total −13.8% → share-normalized")],
 "S3": [(0, "03 · Timestral, called from ClickHouse SQL")],
 "S4": [(0, "Meerkat critic: 6 signals → fleet → ignore"), (0.4, "04 · Connector: 2.13M/day at q90 · 1.45M at median"), (0.8, "Hypothesis · human approves")],
 "S5": [(0, "05 · Langfuse: 2m41s · $0.041 per run"), (0.6, "Approve click → live score")],
 "S6": [(0, "WAPE 0.073 vs 0.084 · 81% in q10–q90"), (0.6, "Forecasts stored — score us next week")],
}
END_CARD = ("Pip Pip Hooray", "github.com/wangunuxe/pip-pip-hooray", 4.0)
V = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30"]
A = ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]

def dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]))

def txt(path, s):
    open(path, "w").write(s); return path

def caption_filters(sid, d, vals):
    caps, out = CAPTIONS[sid], []
    for i, (f, t) in enumerate(caps):
        a, b = f * d, (caps[i + 1][0] * d if i + 1 < len(caps) else d)
        tf = txt(f"out/{sid}_{i}.txt", t.format(**vals))
        out.append(f"drawtext=expansion=none:fontfile={FONT}:textfile={tf}:fontsize=54:fontcolor=white:box=1:boxcolor=black@0.8:boxborderw=24"
                   f":x=(w-text_w)/2:y=h-text_h-70:enable='between(t,{a:.2f},{b:.2f})'")
    return out

def main():
    vals = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else {}
    os.makedirs("out", exist_ok=True)
    parts = ["coldopen/coldopen.mp4"] if os.path.exists("coldopen/coldopen.mp4") else []
    for sid, _ in SEGMENTS:
        d = LEAD + dur(f"audio/{sid}.mp3") + TAIL
        vf = ",".join([f"scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,tpad=stop_mode=clone:stop_duration={d}"]
                      + caption_filters(sid, d, vals))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"clips/{sid}.mp4", "-i", f"audio/{sid}.mp3",
                        "-filter_complex", f"[0:v]{vf}[v];[1:a]adelay={int(LEAD*1000)}|{int(LEAD*1000)},apad[a]",
                        "-map", "[v]", "-map", "[a]", "-t", f"{d:.2f}", *V, *A, f"out/{sid}.mp4"], check=True)
        parts.append(f"out/{sid}.mp4"); print(f"{sid} {d:5.1f}s")
    title, sub, d = END_CARD
    t1, t2 = txt("out/end_1.txt", title), txt("out/end_2.txt", sub)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=black:s=1920x1080:r=30:d={d}",
                    "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo", "-t", str(d),
                    "-vf", f"drawtext=expansion=none:fontfile={FONT}:textfile={t1}:fontsize=120:fontcolor=white:x=(w-text_w)/2:y=h/2-130,"
                           f"drawtext=expansion=none:fontfile={FONT}:textfile={t2}:fontsize=48:fontcolor=white@0.8:x=(w-text_w)/2:y=h/2+40",
                    *V, *A, "out/end.mp4"], check=True)
    parts.append("out/end.mp4")
    txt("out/list.txt", "".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "out/list.txt", "-c", "copy",
                    "-movflags", "+faststart", "out/demo.mp4"], check=True)
    print(f"out/demo.mp4 {dur('out/demo.mp4'):.1f}s")

main()
