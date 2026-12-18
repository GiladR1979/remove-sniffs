# Maintain the portable skill

## Inputs
- Reference files are `remove-sniffs/SKILL.md`, `remove-sniffs/agents/openai.yaml` and `remove-sniffs/scripts/sniffs.py`.
- Regression tests are in `_tools/test_editor.py`.

## Process
1. Keep the agent instructions, editor arguments and [public examples](README.md) consistent.
2. From the repository root run `python3 _tools/test_editor.py` with NumPy, FFmpeg, ffprobe and libx264 available.
3. Package only the three files listed as references, preserving the enclosing skill folder. Keep personal media and review plans outside the repository.

## Outputs
A portable skill folder for installation and an optional ZIP for GitHub Releases. The [demo](demo/CONTEXT.md) stays separate. The scripts and agents directories are Codex resources. The numbered editing steps in the README run in the user's own working directory.

## Check
Unzip into a clean directory. Set `SNIFF_SKILL` to the extracted skill folder and run the same tests. Confirm the published archive matches the tested one. Use the [latest release](https://github.com/GiladR1979/remove-sniffs/releases/latest) as the release record.
