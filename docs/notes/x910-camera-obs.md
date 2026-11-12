# x910-camera-obs

> How to see the X910 tablet screen from macOS — PS4 camera via OBS WebSocket screenshot, never ffmpeg/AVFoundation

The tablet is watched by a PS4 camera in OBS (macOS). Claude has no camera permission: do NOT open "OBS Virtual Camera" / "USB Camera-OV580" / "USB3.0 Video" with ffmpeg or AVFoundation (hangs/fails).

1. Enable `"server_enabled": true` in `~/Library/Application Support/obs-studio/plugin_config/obs-websocket/config.json` (quit OBS with `osascript -e 'quit app "OBS"'`, then `open -a OBS`; port 4455).
2. `cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py /path/shot.png` → source "PS4 Camera", cropped 1280×800 (what the owner sees). Image is rotated ~90° (tablet in landscape).
3. When finished, set `server_enabled` back to false (quit/reopen OBS).

Black image = the screen in front of the camera may be off. Never change `camera_settings.json` without asking. Verified working 2026-11-05 (TWRP 3.7.1_12-0 visible). See [x910-autonomous-loop](x910-autonomous-loop.md).

2026-11-11: when OBS's program scene is not the camera's, the "PS4 Camera" source only refreshes on request: one screenshot returns a stale frame (identical md5). Take 3 shots 2 s apart and read the last.
