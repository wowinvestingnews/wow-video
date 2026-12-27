#!/usr/bin/env python3
"""WoW! Investing: maakt een verticale video (1080x1920) van slide-afbeeldingen + vaste muziek.

Invoer (JSON, via render_jobs in Supabase of als bestand):
  {"video": {"slides": [{"url": "https://.../01.png", "sec": 3}, ...],
             "pad": "video/2026-12-21-midday.mp4",
             "muziek_start": 1.52}}
Uitvoer: mp4 in Supabase Storage (bucket recap) + render_jobs.status = 'klaar' met de publieke url.
"""
import json, os, subprocess, sys, urllib.request, tempfile, pathlib

SB = os.environ.get("SUPABASE_URL", "https://pnzwhkmngpgneuebixqf.supabase.co").rstrip("/")
KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")
MUZIEK = "prive/muziek/corporate-today.mp3"  # staat in de eigen, niet-openbare opslag
FADE = 0.25  # overgang tussen slides (sec)


def sb(method, path, body=None, headers=None):
    h = {"apikey": KEY}
    if not KEY.startswith("sb_"):  # oude service_role-sleutel (JWT) ook als Bearer
        h["Authorization"] = f"Bearer {KEY}"
    h.update(headers or {})
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    if data is not None and "Content-Type" not in h:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{SB}{path}", data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=120) as r:
        t = r.read()
        return json.loads(t) if t and r.headers.get("Content-Type", "").startswith("application/json") else t


def haal_muziek(map_):
    lokaal = os.environ.get("MUZIEK_BESTAND")  # lokale test zonder opslag
    if lokaal:
        return pathlib.Path(lokaal)
    p = map_ / "muziek.mp3"
    p.write_bytes(sb("GET", f"/storage/v1/object/authenticated/{MUZIEK}"))
    if p.stat().st_size < 100_000:
        raise RuntimeError("muziek niet gevonden in de opslag")
    return p


def maak_video(spec, uit):
    slides = spec["slides"]
    tmp = pathlib.Path(tempfile.mkdtemp())
    args = ["ffmpeg", "-y", "-loglevel", "error"]
    for i, s in enumerate(slides):
        p = tmp / f"{i:02d}.png"
        urllib.request.urlretrieve(s["url"], p)
        # elke slide iets langer dan zijn tijd, zodat de overgang de tijd niet opeet
        args += ["-loop", "1", "-framerate", "30", "-t", str(float(s["sec"]) + FADE), "-i", str(p)]
    muziek = haal_muziek(tmp)
    totaal = sum(float(s["sec"]) for s in slides) + FADE
    args += ["-ss", str(spec.get("muziek_start", 1.52)), "-i", str(muziek)]
    f = []
    for i in range(len(slides)):
        f.append(f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x0b0b0c,setsar=1,fps=30,format=yuv420p[v{i}]")
    vorige, t = "v0", float(slides[0]["sec"])
    for i in range(1, len(slides)):
        f.append(f"[{vorige}][v{i}]xfade=transition=fade:duration={FADE}:offset={t:.3f}[x{i}]")
        vorige, t = f"x{i}", t + float(slides[i]["sec"])
    a = len(slides)
    f.append(f"[{a}:a]atrim=0:{totaal:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.5,afade=t=out:st={max(0, totaal - 1.5):.3f}:d=1.5,loudnorm=I=-14:TP=-1.5[a]")
    args += ["-filter_complex", ";".join(f), "-map", f"[{vorige}]", "-map", "[a]",
             "-t", f"{totaal:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(uit)]
    subprocess.run(args, check=True)
    return totaal


def main():
    job = os.environ.get("JOB_ID") or (sys.argv[1] if len(sys.argv) > 1 else "")
    if job.endswith(".json"):  # lokale test
        spec = json.load(open(job))["video"]
        print("video", maak_video(spec, pathlib.Path("test.mp4")), "sec -> test.mp4")
        return
    rij = sb("GET", f"/rest/v1/render_jobs?id=eq.{int(job)}&select=*")[0]
    spec = rij["invoer"]["video"]
    sb("PATCH", f"/rest/v1/render_jobs?id=eq.{int(job)}", {"status": "bezig"}, {"Prefer": "return=minimal"})
    try:
        uit = pathlib.Path(tempfile.mkdtemp()) / "video.mp4"
        sec = maak_video(spec, uit)
        pad = spec["pad"].lstrip("/")
        sb("POST", f"/storage/v1/object/recap/{pad}", uit.read_bytes(), {"Content-Type": "video/mp4", "x-upsert": "true"})
        url = f"{SB}/storage/v1/object/public/recap/{pad}"
        sb("PATCH", f"/rest/v1/render_jobs?id=eq.{int(job)}", {"status": "klaar", "resultaat": {"video_url": url, "sec": sec}}, {"Prefer": "return=minimal"})
        print(url)
    except Exception as e:
        sb("PATCH", f"/rest/v1/render_jobs?id=eq.{int(job)}", {"status": "fout", "resultaat": {"fout": str(e)[:500]}}, {"Prefer": "return=minimal"})
        raise


if __name__ == "__main__":
    main()
