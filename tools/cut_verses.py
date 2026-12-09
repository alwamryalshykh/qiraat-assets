#!/usr/bin/env python3
"""One audio file per بيت, cut from the متن's recording exactly at its bounds.

The timings come from mutoon/<matn>/<reciter>/segments.json: [[start, end], ...] in seconds of
the recording published on the site. That file is the published alignment; the older
mutoon/segments-v2.b64 pack is ignored, because it drifted from the published files (up to
15 s in three groups) and cutting from it puts a بيت at the wrong place in the recording.
A clip is exactly [start, end] of the recording: no silence is added at either end, because
a clip that starts before its بيت plays the last syllable of the بيت before it, and a clip
that ends after its بيت plays the first syllable of the بيت after it. The audio is re-encoded
at the same rate and mono, so a clip is about 40 kB.
"""
import base64
import gzip
import json
import os
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://alwamryalshykh.github.io/qiraat-assets/mutoon/%s/%s/audio.m4a"
MATNS = ("shatibiyyah", "tayyibah", "jazariyyah")
RECITERS = ("swaid", "taha-al-fahd")
RATE = "32k"


def timings():
    """The published timings, as a mapping "<matn>/<reciter>" -> [[start, end], ...]."""
    out = {}
    for matn in MATNS:
        for rec in RECITERS:
            seg_path = os.path.join(ROOT, "mutoon", matn, rec, "segments.json")
            if not os.path.exists(seg_path):
                continue
            with open(seg_path, encoding="utf-8") as f:
                data = json.load(f)
            segs = data["segments"] if isinstance(data, dict) else data
            out["%s/%s" % (matn, rec)] = [[s["start"], s["end"]] for s in segs]
    return out


def jobs():
    spans = timings()
    out = []
    for matn in MATNS:
        for rec in RECITERS:
            segs = spans.get("%s/%s" % (matn, rec))
            if not segs:
                print("missing timings", matn, rec, flush=True)
                continue
            src = os.path.join(ROOT, "src_%s_%s.m4a" % (matn, rec))
            if not os.path.exists(src):
                print("fetch", matn, rec, flush=True)
                urllib.request.urlretrieve(BASE % (matn, rec), src)
            out_dir = os.path.join(ROOT, "mutoon", matn, rec, "verses")
            os.makedirs(out_dir, exist_ok=True)
            for i, s in enumerate(segs):
                a = float(s[0])
                b = float(s[1])
                out.append((src, a, b - a, os.path.join(out_dir, "%04d.m4a" % (i + 1))))
    return out


def cut(job):
    src, start, dur, out = job
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
           "-ss", "%.3f" % start, "-t", "%.3f" % dur, "-i", src,
           "-c:a", "aac", "-b:a", RATE, "-ac", "1", "-movflags", "+faststart", "-y", out]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        print("FAIL", out, p.stderr[-300:], flush=True)
        return False
    return True


def main():
    todo = jobs()
    print("clips:", len(todo), flush=True)
    ok = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for r in ex.map(cut, todo):
            ok += 1 if r else 0
    print("cut ok:", ok, "of", len(todo), flush=True)
    if ok != len(todo):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

# A clip is the بيت itself, nothing before it and nothing after it.
