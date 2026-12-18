---
name: remove-sniffs
description: Find and remove audible nasal sniffs and repeated sniffles between words in spoken videos. Use for a sniff-free edit, a timestamped review, or a tighter cut of a talking-head recording while protecting speech and sync.
---

# Remove sniffs from spoken video

Use the bundled [editor](scripts/sniffs.py) locally. Preserve the original. The default edit reduces the sound during reviewed intervals and copies the video bitstream. Offer a shorter cut when the user wants pauses or visible sniffs removed.

## Prepare

Use Python 3.9+ with NumPy 1.21+ and FFmpeg with ffprobe on PATH. Set `SKILL` to the absolute folder containing this file. Reuse an existing interpreter with NumPy, or run this setup in a POSIX shell.

```sh
ENV_DIR="$HOME/.cache/remove-sniffs/venv"
PY="$ENV_DIR/bin/python"
test -x "$PY" || python3 -m venv "$ENV_DIR"
"$PY" -c 'import numpy' || "$PY" -m pip install 'numpy>=1.21'
TOOL="$SKILL/scripts/sniffs.py"
```

Set `SRC` to the video path. Use one video with a single aligned mono or stereo track. The output is MP4 with AAC. Extra streams such as subtitles, data and attachments are omitted. Check whether they matter before rendering. Use an MP4-compatible picture stream for clean mode. The editor uses temporary disk space for decoded audio and the output.

## Locate and listen

```sh
"$PY" "$TOOL" scan "$SRC" --plan edits.json --reel review.wav
```

- Listen through the source for the characteristic nasal intake, then audition the candidates. The WAV places each in context with a short gap. `reel_s` locates the initial candidate in that reel. All `start` and `end` values are seconds in the original recording. If a tool truncates audio, audition in 15-second chunks.
- Priority reflects broadband noise, duration and separation from voiced sound. Even a high priority can be a word ending, a mouth breath or a click. Check the surrounding words, especially **s**, **sh**, **f**, **th**, and **ch**. Leave ordinary breathing alone unless requested.
- Set every `action` to `remove` or `keep`. Adjust each removal to include the tails and at least 12 ms of clear space inside both edges for fades. Merge a double sniff into one interval if there is no speech between them. Keep uncertain overlaps with dialogue or music and report them. Without listening access or user-confirmed times, return the plan and reel for review.
- If needed, rescan with `--sensitive` using fresh filenames. Add missed sounds directly to `events`, e.g. `{"start": 4.12, "end": 4.43, "action": "remove"}`. Each removal must span 0.04 to 2 seconds. Keep the source hash intact. No matches means no reel. If no removals are warranted, keep the original.

## Render and check

```sh
"$PY" "$TOOL" render "$SRC" --plan edits.json -o cleaned.mp4
```

A raised-cosine fade inside each interval brings the sound down by 60 dB. For a steady audible background, use `--room 12.5` with the actual start of an auditioned, speech-free stretch long enough for the longest edit. This crossfades in the same room tone at each removal.

For a shorter video, add `--mode tighten` with a new output path. This removes whole frames and the corresponding audio from inside softened intervals, keeping about 100 ms or more per interval for pacing. Adjust with `--hold-ms`. Intervals too short to cut are still softened. It creates visible jump cuts, re-encodes H.264, drops chapters, and requires libx264 and constant-rate SDR yuv420p. If timing checks fail, use the full-length mode when appropriate.

Listen across each edit in the rendered file, including consonants at both edges. For a tighter cut, check the joins in playback. Verify duration, audio channels and video frame count against the reported drops. Report the number of edited intervals, any unresolved sounds, and link the video and reviewed plan. A short matched before/after excerpt is useful for comparison.
