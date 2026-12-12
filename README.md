# Gameplay Clipper

A Windows tool that scans gameplay recordings and builds one highlight compilation MP4.

## Download the app

Get the latest portable Windows build from [Releases](https://github.com/Acetech-creations/gameplay-clipper/releases/latest). Extract the full ZIP folder and double-click `run_clipper.bat`. The portable package includes Python runtime, FFmpeg/FFprobe, and the default configuration; it does not require separate Python or FFmpeg installation.

See the [User Manual](USER_MANUAL.md) for installation, use, customization, and troubleshooting.

## Features

- Detects action windows from video motion, audio transients, and game HUD changes.
- Builds one chronological compilation from detected moments, with optional `--top` limit.
- Keeps gunfire and nearby context at normal speed and speeds up longer quiet gaps to 1.5x.
- Adds a configurable intro phrase, creator tag, and lower-panel image.
- Supports CODM, GTA, and a general default preset; can render portrait gameplay or a stacked gameplay/facecam layout.
- Can rank moments with a local Ollama model; offline ranking is used when Ollama is unavailable.
- Optional local Whisper transcription is disabled by default and never downloads model weights implicitly.
- Stores compilation videos separately from JSON metadata and thumbnails.

Detection is heuristic and cannot guarantee every fight will be found. Quiet or muted action can be missed, and other sharp sounds can look like gunfire.

## Run from source

Source setup requires Windows, Python 3, FFmpeg, and FFprobe on `PATH`. Install the listed Python packages with `python -m pip install -r requirements.txt`.

Double-click `run_clipper.bat` to open the video picker, or pass a file/folder:

```bat
run_clipper.bat "C:\Videos\match.mp4"
```

Choose a game preset explicitly if needed:

```bat
python clip.py --game codm "C:\Videos\match.mp4"
python clip.py --game gta6 --streamer --cam-file "C:\Videos\facecam.mp4" "C:\Videos\match.mp4"
```

By default, compilations go to `%USERPROFILE%\Downloads\clips`; JSON metadata and thumbnails go to `%USERPROFILE%\Downloads\clips_metadata`. Paths can be changed with a local `.env` file. Keep `.env` private; it is ignored by Git.

Customize `config/branding.json` and replace `assets/lower_panel_cards.png` to use your own tag, phrase, and art. Set `ENABLE_WHISPER=1` only when Whisper and its model weights are already installed locally. Ollama settings are in `.env.example`.
