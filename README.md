# Remove Sniffs

A Codex skill and local Python editor for removing nasal sniffs between words. Keep the speaker’s natural pauses and every video frame, or make a shorter cut with matching audio and video edits.

**[Download the skill](https://github.com/GiladR1979/remove-sniffs/releases/latest/download/remove-sniffs.zip)** · [Install in Codex](#install-in-codex) · [Use the command line](#use-the-command-line)

## Hear the difference

Turn the sound on. Each of the three passages plays twice, original first and cleaned second. Listen for the double sniff after “with you guys.”

https://github.com/user-attachments/assets/338b8572-d417-4d08-aa36-fab5bdc41460

[Download the 19-second demo](https://raw.githubusercontent.com/GiladR1979/remove-sniffs/main/demo/before-and-after.mp4) · Original video by **[Sensitive Soci3ty](https://www.youtube.com/@SENZ15)** on YouTube · [Watch the source from 0:57](https://www.youtube.com/watch?v=S5M67d-W8wk&t=57s)

## Install in Codex

1. Download [remove-sniffs.zip](https://github.com/GiladR1979/remove-sniffs/releases/latest/download/remove-sniffs.zip) and extract the `remove-sniffs` folder into `~/.codex/skills/`. If you use a custom Codex home, use its `skills/` directory.
2. Make sure Python 3.9 or newer, FFmpeg and ffprobe are available. The [skill](remove-sniffs/SKILL.md) includes setup for NumPy.
3. Start a new Codex session, attach a video and try this prompt.

> Use $remove-sniffs on this video. Remove nasal sniffs, keep ordinary breaths and preserve the original timing.

The scanner looks for short bursts of noise between words. It builds a listening reel so you or an audio-capable agent can check each candidate. If the agent can’t listen, it returns the reel and timestamps for you to review. The Python editor runs locally and needs no API key.

## Choose the edit

| Mode | What changes | Best for |
| --- | --- | --- |
| **Clean** (default) | Lowers sound by 60 dB inside reviewed intervals with 12 ms fades. Copies the video stream. | Keeping the picture and timing intact |
| **Tighten** | Removes whole frames and matching audio from the middle of those intervals. Re-encodes the picture as H.264. | Shorter pauses where visible jumps are acceptable |

For the 106-second recording behind the demo, the scanner suggested 26 candidates. Listening and adjusting the boundaries led to 17 edits. Clean preserved all 6,354 original frames. Tighten removed 274 frames, shortening the recording by 4.57 seconds.

## Use the command line

Run these commands from a clone of this repository on macOS or Linux. Replace `input.mp4` with your recording.

### 1. Scan

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install 'numpy>=1.21'
TOOL=remove-sniffs/scripts/sniffs.py
python "$TOOL" scan input.mp4 --plan edits.json --reel review.wav
```

### 2. Listen and review

Listen to `review.wav` and edit `edits.json`. For each event, change `"action": "review"` to `"remove"` or `"keep"`. The `reel_s` value locates the sound in the reel. The `start` and `end` values refer to the original video in seconds.

Listen for **s**, **sh**, **f** and **th** at word boundaries. If a sniff overlaps speech, keep it. The editor reduces everything in the selected interval. Leave 12 ms of clear space at each edge for the fades. If no candidates appear, try `--sensitive` with fresh output names.

### 3. Render

```sh
python "$TOOL" render input.mp4 --plan edits.json -o cleaned.mp4
python "$TOOL" render input.mp4 --plan edits.json --mode tighten -o shorter.mp4
```

The editor checks that the plan matches the source and refuses to overwrite existing files. For steady background noise, see [room tone replacement](remove-sniffs/SKILL.md#render-and-check).

## Supported recordings

Use a video with one aligned mono or stereo audio track. Both modes produce MP4 with AAC audio and omit extra streams such as subtitles. Clean expects MP4-compatible video. Tighten requires constant-rate SDR `yuv420p` video and an FFmpeg build with `libx264`.

To run the [tests](_tools/test_editor.py), use `python _tools/test_editor.py`. The tests generate their own media.
