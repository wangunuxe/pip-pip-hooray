import asyncio, json, os, subprocess, sys, edge_tts
from narration import SEGMENTS
VOICE = os.environ.get("VOICE", "en-US-AndrewNeural"); RATE = os.environ.get("RATE", "+10%")
vals = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else {}
async def main():
    os.makedirs("audio", exist_ok=True); total = 0
    for sid, text in SEGMENTS:
        t = text.format(**vals)
        await edge_tts.Communicate(t, VOICE, rate=RATE).save(f"audio/{sid}.mp3")
        d = float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f"audio/{sid}.mp3"]))
        total += d; print(f"{sid} {d:5.1f}s  words={len(t.split())}")
    print(f"total {total:.1f}s")
asyncio.run(main())
