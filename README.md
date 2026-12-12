# Gameplay Clipper

A local Windows tool that scans gameplay recordings and builds one highlight compilation MP4.

## Features

- Detects candidate action windows from video motion, audio transients, and game HUD changes.
- Builds one chronological compilation from detected moments, with optional `--top` limit.
- Keeps gunfire and nearby context at normal speed and speeds up longer quiet gaps to 1.5x.
- Adds the intro phrase “Tryna clutch lobbies till I go Pro”, the `#yb_ace亗` tag, and the lower-panel card image.
- Supports CODM, GTA, and a general default preset; can render portrait gameplay or a stacked gameplay/facecam layout.
- Can rank moments with a local Ollama model; offline ranking is used when Ollama is unavailable.
- Optional local Whisper transcription is disabled by default and never downloads model weights implicitly.
- Stores compilation videos separately from JSON metadata and thumbnails.

Detection is heuristic and cannot guarantee every fight will be found. Quiet or muted action can be missed, and other sharp sounds can look like gunfire.

## Requirements

- Windows, Python 3, FFmpeg, and FFprobe on `PATH`.
- Optional: Ollama with a model already installed locally.
- Optional: `faster-whisper` plus locally installed model weights for speech captions.

Install Python packages with `python -m pip install -r requirements.txt`.

## Run

Double-click `run_clipper.bat` to open the video picker, or pass a file/folder:

```bat
run_clipper.bat "C:\Videos\match.mp4"
```

Choose a game preset explicitly if needed:

```bat
python clip.py --game codm "C:\Videos\match.mp4"
python clip.py --game gta6 --streamer --cam-file "C:\Videos\facecam.mp4" "C:\Videos\match.mp4"
```

By default, compilations go to `%USERPROFILE%\Downloads\clips`; JSON metadata and thumbnails go to `%USERPROFILE%\Downloads\clips_metadata`. Paths can be changed with `CLIPS_DIR` and `CLIP_METADATA_DIR` in a local `.env` file. Keep `.env` private; it is ignored by Git.

Set `ENABLE_WHISPER=1` only when Whisper and its model weights are already installed locally. Ollama settings are in `.env.example`.
