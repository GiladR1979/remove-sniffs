#!/usr/bin/env python3
"""Find sniff candidates in spoken videos and apply reviewed edits locally."""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

import numpy as np

RATE = 16000
HOP = 80                   # 5 ms between analysis windows
STEP = HOP / RATE
FF = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-xerror"]
PROBE = ["ffprobe", "-v", "error"]


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def streams(path):
    data = json.loads(subprocess.check_output(
        PROBE + ["-show_streams", "-of", "json", str(path)]))["streams"]
    v = [s for s in data if s["codec_type"] == "video"
         and not s.get("disposition", {}).get("attached_pic")]
    a = [s for s in data if s["codec_type"] == "audio"]
    if len(v) != 1 or len(a) != 1 or a[0]["channels"] not in (1, 2):
        raise ValueError("Supply one video and one mono or stereo soundtrack.")
    v, a = v[0], a[0]
    if abs(float(v.get("start_time", 0)) - float(a.get("start_time", 0))) > .002:
        raise ValueError("Align audio and video start times before editing.")
    return v, a


def decode(src, path, rate, channels):
    subprocess.run(FF + ["-i", str(src), "-map", "0:a:0", "-ar", str(rate),
                         "-ac", str(channels), "-f", "f32le", str(path)], check=True)
    return np.memmap(path, dtype="<f4", mode="r").reshape(-1, channels)


def features(y):
    """Compact per-frame features. Keep FFT scratch space independent of clip length."""
    length = 400
    window = np.hanning(length).astype(np.float32)
    freq = np.fft.rfftfreq(512, 1 / RATE)
    edges = [90, 400, 950, 2000, 4100, 7200]
    bands = [(freq >= a) & (freq < b) for a, b in zip(edges, edges[1:])]
    z = np.empty(((len(y) + HOP - 1) // HOP, 7), np.float32)
    for i in range(0, len(z), 2000):
        j = min(len(z), i + 2000)
        left = i * HOP - length // 2
        right = (j - 1) * HOP + length // 2
        chunk = np.pad(y[max(left, 0):right], (max(0, -left), max(0, right - len(y))))
        frames = np.lib.stride_tricks.sliding_window_view(chunk, length)[::HOP]
        power = abs(np.fft.rfft(frames * window, n=512)) ** 2
        power *= 2 / (512 * np.sum(window ** 2))
        power[:, freq < 90] = 0

        def db(p):
            return 10 * np.log10(1e-13 + p.sum(axis=1))

        z[i:j, 0] = db(power)
        for k, band in enumerate(bands, 1):
            z[i:j, k] = db(power[:, band])
        p = power[:, (freq >= 250) & (freq < 7200)] + 1e-14
        z[i:j, 6] = np.exp(np.log(p).mean(axis=1)) / p.mean(axis=1)
    return z


def detect(y, sensitive=False):
    """Look for isolated, sustained broadband bursts. The rank is a review aid."""
    z = features(y)
    rms, low, _, mid, upper, high, flat = z.T
    # Adapt to recording gain, with overlapping context near block boundaries.
    ref = np.empty_like(rms)
    span = int(20 / STEP)
    for i in range(0, len(z), span):
        context = rms[max(i - span // 2, 0):i + span * 3 // 2]
        ref[i:i + span] = max(-45, np.percentile(context, 90))
    level = ref - (54 if sensitive else 49)
    mask = ((flat > (.065 if sensitive else .10)) & (upper > level)
            & (high > level - 5) & (upper > low - 15) & (high < upper + 8))
    idx = np.flatnonzero(mask)
    if not idx.size:
        return []
    results = []
    for group in np.split(idx, np.flatnonzero(np.diff(idx) > 7) + 1):
        if len(group) < (9 if sensitive else 13):
            continue
        a, b = int(group[0]), int(group[-1]) + 1
        if (b - a) * STEP > 1.2:
            continue
        strongest = group[upper[group] > upper[group].max() - 14]
        if len(strongest) < (7 if sensitive else 10):
            continue
        # Silence on both sides separates most sniffs from /s/, /f/, and /sh/.
        def margin(part):
            return ref[a] - np.percentile(part, 20) if len(part) else 60

        pre = margin(rms[max(0, a - 16):a])
        post = margin(rms[b:b + 16])
        breadth = np.median(flat[strongest])
        slope = np.median(upper[strongest] - mid[strongest])
        if not sensitive:
            if min(pre, post) < 17 or max(pre, post) < 26 or slope > 19:
                continue
        elif min(pre, post) < 8 or max(pre, post) < 18:
            continue
        likely = min(pre, post) >= 24 and breadth >= .17 and len(strongest) >= 18
        start = max(0, a - 5)
        end = min(len(z), b + 6)
        results.append(dict(start=round(start * STEP, 3),
                            end=round(min(end * STEP, len(y) / RATE), 5),
                            priority="high" if likely else "check", action="review"))
    return results


def write_reel(y, events, dest):
    """Context clips in timeline order, separated by a short silent gap."""
    with wave.open(str(dest), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        for event in events:
            a = max(0, round((event["start"] - .52) * RATE))
            b = min(len(y), round((event["end"] + .52) * RATE))
            event["reel_s"] = round((w.tell() - a) / RATE + event["start"], 3)
            part = y[a:b].copy()
            n = min(len(part) // 2, 128)
            if n:
                part[:n] *= np.linspace(0, 1, n)
                part[-n:] *= np.linspace(1, 0, n)
            w.writeframes((np.clip(part, -1, 1) * 32767).astype("<i2").tobytes())
            w.writeframes(bytes(2 * int(.23 * RATE)))


def new_file(path):
    if path.exists() or path.is_symlink():
        raise ValueError(f"Choose a new path. Already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)


def scan(args, tmp):
    new_file(args.plan)
    if args.reel:
        new_file(args.reel)
        if args.reel == args.plan:
            raise ValueError("Use different paths for plan and reel.")
    streams(args.input)
    y = decode(args.input, tmp / "mono.raw", RATE, 1)[:, 0]
    events = detect(y, args.sensitive)
    if args.reel and events:
        write_reel(y, events, args.reel)
    with args.plan.open("x", encoding="utf8") as f:
        json.dump(dict(sha256=digest(args.input), duration_s=len(y) / RATE,
                       events=events), f, indent=2, allow_nan=False)
        f.write("\n")
    print(f"{len(events)} candidates. Listen and set each action to remove or keep.")
    if not events:
        print("No matches. No reel written. Try --sensitive or add reviewed times.")


def decisions(plan, src, duration):
    if plan["sha256"] != digest(src):
        raise ValueError("The plan belongs to a different source file.")
    edits = []
    for i, event in enumerate(plan["events"], 1):
        action = event["action"]
        if action not in ("keep", "remove"):
            raise ValueError(f"Review event {i} and mark it keep or remove.")
        if action == "remove":
            a, b = float(event["start"]), float(event["end"])
            if not 0 <= a < b <= duration + .0001 or not .04 - 1e-9 <= b - a <= 2 + 1e-9:
                raise ValueError(f"Invalid interval {i}. Use 40 ms to 2 s inside the audio.")
            edits.append((a, min(duration, b)))
    edits.sort()
    if not edits:
        raise ValueError("No removals selected. Keep the original.")
    if any(c < b for (_, b), (c, _) in zip(edits, edits[1:])):
        raise ValueError("Merge overlapping removals and check the edges.")
    return edits


def constant_rate(src, video):
    """Reject VFR and discontinuities before editing by frame number."""
    if video.get("pix_fmt") != "yuv420p" or video.get("color_transfer") in ("smpte2084", "arib-std-b67"):
        raise ValueError("Tightening requires SDR yuv420p video. Use clean mode.")
    try:
        rate = Fraction(video["avg_frame_rate"])
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("No reliable frame rate. Use clean mode.") from exc
    raw = subprocess.check_output(PROBE + [
        "-select_streams", "V:0", "-show_entries", "packet=pts_time",
        "-of", "csv=p=0", str(src)], text=True)
    pts = np.sort([float(line.split(",")[0]) for line in raw.splitlines() if line.strip()])
    if (rate <= 0 or not len(pts) or
            np.max(abs(pts - pts[0] - np.arange(len(pts)) / float(rate))) > .0011):
        raise ValueError("Tightening requires constant frame timing. Use clean mode.")
    return rate, len(pts)


def soften(samples, rate, edits, room=None):
    """Edit only the selected ranges. All channels use the same envelope."""
    for a, b in edits:
        i, j = round(a * rate), round(b * rate)
        n = j - i
        fade = min(round(.012 * rate), n // 3)
        mix = np.ones((n, 1), dtype=np.float32)
        mix[:fade, 0] = .5 - .5 * np.cos(np.linspace(0, math.pi, fade))
        mix[-fade:] = mix[:fade][::-1]
        if room is None:
            samples[i:j] *= 1 - .999 * mix
        else:
            k = round(room * rate)
            if k < 0 or k + n > len(samples) or any(
                    start < (k + n) / rate and end > k / rate for start, end in edits):
                raise ValueError("Choose a clean room sample outside all removals.")
            samples[i:j] = samples[i:j] * (1 - mix) + samples[k:k + n] * mix


def tighten(samples, sr, edits, fps, hold):
    """Drop whole frames from edit interiors. Round cumulative audio loss once."""
    cuts = []
    dropped = 0
    read = write = 0
    for a, b in edits:
        pad = max(.016, hold / 2)
        start, stop = math.ceil((a + pad) * fps), math.floor((b - pad) * fps)
        if start >= stop:
            continue
        cuts.append((start, stop))
        i = round(start * sr / fps)
        count = i - read
        # Move towards the beginning, bounding copies even for sparse edits.
        if read != write:
            for k in range(0, count, sr * 10):
                m = min(sr * 10, count - k)
                samples[write+k:write+k+m] = samples[read+k:read+k+m].copy()
        write += count
        dropped += stop - start
        read = write + round(dropped * sr / fps)
    if not cuts:
        raise ValueError("No frames to cut at this hold time. Use clean mode.")
    for k in range(read, len(samples), sr * 10):
        part = samples[k:k+sr*10].copy()
        samples[write:write+len(part)] = part
        write += len(part)
    return cuts, write


def render(args, tmp):
    new_file(args.output)
    if args.output.suffix.lower() != ".mp4":
        raise ValueError("Use a new .mp4 output.")
    v, a = streams(args.input)
    sr, channels = int(a["sample_rate"]), a["channels"]
    plan = json.loads(args.plan.read_text(encoding="utf8"))
    pcm = tmp / "sound.raw"
    x = decode(args.input, pcm, sr, channels)
    count = len(x)
    del x
    if "duration" in a and abs(count / sr - float(a["duration"])) > .05:
        raise ValueError("Decoded audio has discontinuities. Align the source first.")
    edits = decisions(plan, args.input, count / sr)
    samples = np.memmap(pcm, dtype="<f4", mode="r+", shape=(count, channels))
    soften(samples, sr, edits, args.room)
    opts = ["-c:v", "copy", "-map_chapters", "0"]
    expected = int(v.get("nb_frames", 0))
    dropped = 0
    if args.mode == "tighten":
        if args.room is not None:
            raise ValueError("Room replacement is available in clean mode.")
        fps, total = constant_rate(args.input, v)
        if abs(count / sr - total / float(fps)) > max(.06, 1.5 / float(fps)):
            raise ValueError("Different track durations. Use clean mode.")
        cuts, count = tighten(samples, sr, edits, fps, args.hold_ms / 1000)
        dropped = sum(t - s for s, t in cuts)
        expected = total - dropped
        test = "+".join(f"between(n,{s},{t-1})" for s, t in cuts)
        graph = f"select='not({test})',setpts=N*{fps.denominator}/({fps.numerator}*TB)"
        opts = ["-vf", graph]
        if len(graph) > 24000:
            # Recent FFmpeg builds can read filters from disk for long recordings.
            vf = tmp / "cut.filter"
            vf.write_text(graph)
            opts = ["-/filter:v", str(vf)]
        opts += ["-r", str(fps), "-c:v", "libx264",
                "-crf", "17", "-preset", "veryfast", "-map_chapters", "-1"]
    samples.flush()
    del samples
    with pcm.open("r+b") as f:
        f.truncate(count * channels * 4)
    result = tmp / "output.mp4"
    language = a.get("tags", {}).get("language", "und")
    subprocess.run(FF + ["-i", str(args.input), "-f", "f32le", "-ar", str(sr),
                         "-ac", str(channels), "-i", str(pcm), "-map", "0:V:0",
                         "-map", "1:a:0"] + opts + [
                         "-metadata:s:a:0", "language=" + language, "-c:a", "aac",
                         "-b:a", "256k" if channels == 2 else "160k",
                         "-movflags", "+faststart", str(result)], check=True)
    vo, ao = streams(result)
    if (expected and int(vo.get("nb_frames", -1)) != expected
            or abs(float(ao["duration"]) - count / sr) > .025
            or int(ao["channels"]) != channels or int(ao["sample_rate"]) != sr):
        raise ValueError("Output timing, sample rate or channel count changed unexpectedly.")
    if args.mode == "clean" and any(v.get(k) != vo.get(k) for k in ("width", "height", "codec_name")):
        raise ValueError("Unexpected video change.")
    new_file(args.output)
    result.rename(args.output)
    print(json.dumps(dict(mode=args.mode, removals=len(edits), frames_dropped=dropped,
                          frames=int(vo["nb_frames"]), video_s=float(vo["duration"]),
                          audio_s=float(ao["duration"])), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("scan", "render"):
        p = commands.add_parser(name)
        p.add_argument("input", type=Path)
        p.add_argument("--plan", type=Path, required=True, help="review decisions in JSON")
        if name == "scan":
            p.add_argument("--reel", type=Path, help="candidate reel in WAV format")
            p.add_argument("--sensitive", action="store_true", help="include weaker matches")
        else:
            p.add_argument("-o", "--output", type=Path, required=True)
            p.add_argument("--mode", choices=["clean", "tighten"], default="clean")
            p.add_argument("--hold-ms", type=int, default=100,
                           help="minimum of each edit to retain in tighten mode (default 100)")
            p.add_argument("--room", type=float, help="clean mode room tone start in seconds")
    args = parser.parse_args()
    args.input = args.input.resolve(strict=True)
    args.plan = args.plan.absolute()
    if args.command == "scan" and args.reel:
        args.reel = args.reel.absolute()
    if args.command == "render":
        args.output = args.output.absolute()
        if args.room is not None and (not math.isfinite(args.room) or args.room < 0):
            parser.error("room tone start must be a nonnegative time")
        if args.hold_ms < 0:
            parser.error("hold time must be nonnegative")
        args.output.parent.mkdir(parents=True, exist_ok=True)
    parent = args.output.parent if args.command == "render" else None
    with tempfile.TemporaryDirectory(dir=parent) as path:
        (scan if args.command == "scan" else render)(args, Path(path))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as e:
        sys.exit(f"sniffs: {e}")
