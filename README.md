# ContentGuard

ContentGuard is a local desktop application that scans video files for explicit content and automatically skips those segments during playback. It runs entirely offline — no cloud API, no GPU required — and is optimised for older CPUs. Select a video, wait a few minutes for the one-time scan, then click Play; MPV will play the file and jump past any flagged regions automatically.

---

## Install

### System dependencies

**Windows:**
1. Download MPV from https://mpv.io/installation/ and add to PATH.
2. Download `mpv-dev` (contains `libmpv-2.dll`) and place the DLL in the project folder or on PATH.
3. Install FFmpeg from https://ffmpeg.org/download.html and add to PATH.
4. Python ships with `tkinter` on Windows — no extra step needed.

**macOS:**
```bash
brew install mpv ffmpeg
# If tkinter is missing: brew install python-tk@3.11
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt install mpv ffmpeg python3-tk
```

### Python dependencies

```bash
pip install -r requirements.txt
```

> **First run:** the nudenet model (~90MB) is downloaded automatically to `~/.nudenet/`. An internet connection is required for this one-time download. After that, the app works fully offline.

---

## Run

```bash
python main.py
```

---

## Usage

1. Click **Open Video File** and select an `.mp4` or `.mkv` file.
2. Wait for the scan to complete (roughly 2–3 minutes for a 90-minute film on a modern CPU; longer on older hardware).
3. Review the detected markers. Click **Play** — MPV opens in its own window and skips past flagged segments automatically.
4. Toggle **Auto-skip ON/OFF** in the control panel at any time during playback.
5. The scan result is cached — reopening the same file is instant.

---

## Configuring thresholds

Edit `config.ini` to tune the scanner and player behaviour:

```ini
[scanner]
sweep_interval = 4.0       # Seconds between sampled frames
sweep_threshold = 0.40     # Stage-1 flag threshold
confirm_threshold = 0.60   # Stage-2 marker write threshold
min_marker_duration = 2.0  # Minimum scene length to create a marker

[player]
skip_duration = 10.0       # Leapfrog stride (seconds)
resume_offset = 1.5        # Seconds past marker end to resume
poll_interval_ms = 500     # How often the skip engine checks the playhead
skip_trigger_window = 2.0  # Seconds ahead to look for an upcoming marker
```

Lower thresholds flag more content (more false positives). Higher thresholds are stricter.

---

## What the classifier detects

ContentGuard uses the [nudenet](https://github.com/notAI-tech/NudeNet) NudeClassifier, which scores frames for nudity and sexual content only. It does **not** detect violence, drug use, or other types of mature content.
