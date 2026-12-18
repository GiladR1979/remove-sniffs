# Remove Sniffs

A Codex skill and local Python editor for removing nasal sniffs between words in spoken videos. Keep every frame of the original video, or shorten the pauses with matching audio and video cuts.

**[Watch the 19-second before-and-after demo](https://raw.githubusercontent.com/GiladR1979/remove-sniffs/main/demo/before-and-after.mp4)** · [Install the skill](#install-the-skill)

[![Original audio and highlighted sniff intervals. Click for the before-and-after video.](demo/preview.png)](https://raw.githubusercontent.com/GiladR1979/remove-sniffs/main/demo/before-and-after.mp4)

Turn the sound on. Each passage plays twice, first with the original audio and then with the sniffs removed. Listen for the double sniff after “with you guys.”

**Original video by [Sensitive Soci3ty](https://www.youtube.com/@SENZ15) on YouTube** · [Watch the original from 0:57](https://www.youtube.com/watch?v=S5M67d-W8wk&t=57s)

## Install the skill

Copy the [remove-sniffs folder](remove-sniffs/) into your Codex skills directory. On macOS or Linux, run the following for a fresh install.

```sh
git clone https://github.com/GiladR1979/remove-sniffs.git
mkdir -p ~/.codex/skills
cp -R remove-sniffs/remove-sniffs ~/.codex/skills/
```

The editor needs Python 3.9+, NumPy 1.21+, FFmpeg and ffprobe. Open a new Codex session, attach your video and ask:

> Use $remove-sniffs on this video. Remove nasal sniffs, keep natural breaths and preserve the original timing.

## How it works

The scanner finds short bursts of broadband noise and creates a listening reel with nearby speech. Review each candidate before rendering. Consonants like **s**, **sh** and **f** can sound similar to a sniff.

- **Clean** reduces reviewed intervals by 60 dB with short fades and copies the original video stream.
- **Tighten** removes whole frames and the matching audio from inside those intervals. This shortens the video and creates visible jump cuts.

The [skill instructions](remove-sniffs/SKILL.md) include the full command-line workflow, room tone replacement and troubleshooting.
