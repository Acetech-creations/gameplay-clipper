# Gameplay Clipper User Manual

This manual covers the portable Windows app and the Python source version.

## Download the portable app

1. Open the repository's [latest release](https://github.com/Acetech-creations/gameplay-clipper/releases/latest).
2. Download `gameplay-clipper-windows.zip` and extract the **whole** folder.
3. Double-click `run_clipper.bat` and select one or more gameplay videos.
4. If the filename does not identify the game, choose CODM, GTA, or the default preset when prompted.

The portable build includes the app runtime and FFmpeg. It does not require Python or a separate FFmpeg installation. It is for 64-bit Windows 10 or later. Keep the `ffmpeg`, `config`, and `assets` folders beside the launcher and executable.

## What it creates

- One compilation MP4 per source video in `%USERPROFILE%\Downloads\clips`, targeting about one quarter of the source duration.
- All detected fight intervals are retained and split into manageable segments. When their combined footage is too long, the app speeds it up (up to 4x) instead of dropping lower-ranked fights. The intro remains at normal speed for its first 3 seconds, and the final 5 seconds remain at normal speed.
- JSON metadata and a thumbnail in `%USERPROFILE%\Downloads\clips_metadata`.
- A vertical edit with the whole landscape CODM screen visible in a blurred frame, plus the lower-panel image.
- The branding intro at the beginning of the compilation and the creator tag on segments.
- Gunfire and quiet gaps are sped up as needed to approach the quarter-length target. Faster playback can make action harder to follow; use the source video if you need the original pacing.

Detection uses motion, audio transients, and HUD changes. It can miss muted or very quiet fights, and may treat other sharp sounds as action.

## Customize the app preview

Edit `config\branding.json` in the extracted app folder with Notepad. Keep it valid JSON and save it before launching the app:

```json
{
  "name": "#your_name",
  "intro_phrase": "Your phrase goes here",
  "panel_image": "assets/lower_panel_cards.png"
}
```

- Change `name` to the tag shown on the clips.
- Change `intro_phrase` to the words shown for the first three seconds. The app lays it out in two lines automatically.
- To replace the card image, save your PNG as `assets\lower_panel_cards.png`. The renderer preserves its aspect ratio and crops to fill the panel, so it does not stretch the art. Keep the `panel_image` path in the JSON matched to the file.

Make a copy of the original image and `branding.json` before changing them. If the preview does not change, check that you edited the extracted app folder you launch.

For the source version, edit the same `config/branding.json` and `assets/lower_panel_cards.png`, then run `run_clipper.bat`.

## Optional features

- **Ollama:** install Ollama and pull the text model named in `.env.example` (`qwen3:1.7b`). The app can still make compilations without it; it falls back to offline ranking.
- **Whisper captions:** not included in the portable app. In a Python source setup, install the optional Python dependencies and local Whisper model weights, then set `ENABLE_WHISPER=1` in `.env`. The app does not download model weights automatically.
- **Source setup:** install Python 3, FFmpeg/FFprobe on `PATH`, then run `python -m pip install -r requirements.txt` and double-click `run_clipper.bat`.

## Troubleshooting

- **The file picker does not open:** use `run_clipper.bat` from the extracted folder, not the ZIP preview.
- **FFmpeg not found:** re-extract the whole portable package so its `ffmpeg\bin` folder is beside `run_clipper.bat`.
- **The app appears to do nothing:** run `run_clipper.bat` so the console shows progress and errors.
- **Ollama warning or timeout:** ensure Ollama is running locally, or continue with offline ranking.
- **No fight selected:** detection is heuristic. Try another video or use the Python source version for settings and diagnostics.

## Third-party FFmpeg notice

The portable package contains a separate FFmpeg Essentials build from [Gyan's Windows builds](https://www.gyan.dev/ffmpeg/builds/), licensed as GPLv3. The package includes a copy of the GPLv3 license and a version/source notice. FFmpeg is a separate executable invoked by the clipper.
