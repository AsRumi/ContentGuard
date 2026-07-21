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

> **First run:** the bundled nudenet detector ships with the `nudenet` package — no separate download is required to run the app.

### Recommended: high-accuracy detector (`640m`)

The `nudenet` package bundles only the **320n** ("nano") detector, which is fast but weak — it misses a lot of nudity and sex scenes, especially in wide shots. For usable accuracy, download the larger **`640m`** model and place it in `models/`:

1. Download `640m.onnx` from the NudeNet releases page:
   https://github.com/notAI-tech/NudeNet/releases/download/v3.4-weights/640m.onnx
2. Save it as `models/640m.onnx` in the project root.

ContentGuard auto-detects `models/640m.onnx` on startup and uses it instead of the bundled nano model (you'll see `Using high-accuracy model` in the console). If the file is absent it falls back to the nano model automatically.

### Recommended: NSFW classifier (`nsfw.onnx`)

nudenet only detects *named body parts*. To also catch sex scenes and nudity where no single part is cleanly visible, ContentGuard can run a whole-frame NSFW classifier as a second model. Download one and save it as `models/nsfw.onnx`:

1. Download the quantized ONNX (≈85 MB, CPU-friendly, no PyTorch needed):
   https://huggingface.co/AdamCodd/vit-base-nsfw-detector/resolve/main/onnx/model_quantized.onnx
2. Save it as `models/nsfw.onnx` in the project root.

It's auto-detected on startup (`NSFW classifier ON` in the console) and enabled via the `[nsfw]` section of `config.ini`. If the file is missing, the signal is silently skipped.

**Using a different model?** The `[nsfw]` config is generic. To use `Falconsai/nsfw_image_detection` instead, export it to ONNX, save as `models/nsfw.onnx`, and set `input_size = 224` (normalization stays `0.5`). Adjust `nsfw_index` if the model's label order differs (check its `config.json` → `id2label`).

> **Performance note:** the NSFW classifier is a 384px Vision Transformer — the heaviest per-frame step (~0.5–1s on a modern CPU, more on older hardware). It runs once per file, then results are cached. If scans feel too slow, increase `sweep_interval` in `config.ini` (e.g. `4.0`) or disable a signal you don't need.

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

### Reviewing / editing markers (export & import)

If you want to check the timestamps yourself before playing — remove false positives or add scenes the scanner missed — use the buttons in the control panel:

- **Export Timestamps (.txt)** — saves the markers to a plain-text file, one per line:
  ```
  # ContentGuard timestamps for: movie.mp4
  00:18:42 --> 00:19:15   (conf: 0.87)
  00:44:03 --> 00:44:51   (conf: 0.92)
  ```
- Edit the file in any text editor: delete lines to drop markers, or add your own lines in the same `HH:MM:SS --> HH:MM:SS` format (the `(conf: ...)` note is optional). Lines starting with `#` and blank lines are ignored. `MM:SS` and plain seconds are also accepted.
- **Import Timestamps (.txt)** — loads your edited file, replaces the marker list, and updates the cache so your curated version is used for playback and future opens. Overlapping entries are merged and sorted automatically; invalid lines are reported and skipped. (Import is disabled while a video is playing.)

---

## Configuring thresholds

Edit `config.ini` to tune the scanner and player behaviour:

```ini
[scanner]
sweep_interval = 2.0          # Seconds between sampled frames
sweep_threshold = 0.30        # Stage-1 flag threshold
confirm_threshold = 0.45      # Stage-2 marker write threshold
min_marker_duration = 2.0     # Minimum scene length to create a marker
skin_detection = true         # Also skip on large areas of bare skin
skin_fraction_trigger = 0.40  # Skip when ~40% of the frame is skin (lower = more aggressive)

[nsfw]
enabled = true                # Whole-frame NSFW classifier (needs models/nsfw.onnx)
threshold = 0.50              # P(nsfw) at/above which to skip (lower = more aggressive)
input_size = 384             # 384 for AdamCodd; 224 for Falconsai
norm_mean = 0.5
norm_std = 0.5
nsfw_index = 1               # Output index of the "nsfw" class

[player]
skip_duration = 10.0       # Leapfrog stride (seconds)
resume_offset = 1.5        # Seconds past marker end to resume
poll_interval_ms = 500     # How often the skip engine checks the playhead
skip_trigger_window = 2.0  # Seconds ahead to look for an upcoming marker
```

Lower thresholds flag more content (more false positives). Higher thresholds are stricter.

---

## What the classifier detects

ContentGuard combines two signals to decide whether a frame is explicit:

1. **[nudenet](https://github.com/notAI-tech/NudeNet) `NudeDetector`** — localises exposed body parts (genitalia, breasts, buttocks, anus). Precise, but blind to "lots of skin" and weak on some parts (notably male genitalia).
2. **Skin-exposure analysis** (OpenCV) — measures the fraction of the frame that is bare skin and flags scenes above `skin_fraction_trigger`. This catches near-nudity and large areas of skin, since those frames are mostly skin.
3. **NSFW classifier** (optional, `models/nsfw.onnx`) — a whole-frame Vision Transformer that scores how sexual/explicit the frame is regardless of which part is visible. Catches sex scenes and genitalia the part-detector misses.

A frame is flagged if **any** signal fires. Tune sensitivity with `skin_fraction_trigger` and the `[nsfw] threshold` in `config.ini` (lower skips more; raise them if innocent scenes get skipped). Each signal can be disabled independently.

It scores for nudity and sexual/skin content only. It does **not** detect violence, drug use, or other types of mature content.
