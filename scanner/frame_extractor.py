import av
from PIL import Image


class FrameExtractor:
    # Longest-side cap for frames handed to the detector. The NudeNet detector
    # pads to a square and downsamples to its own input resolution (320 or 640),
    # so we only need to preserve detail comfortably above that. Downscaling
    # *while preserving aspect ratio* keeps CPU/IO reasonable without the
    # distortion that a forced square resize would introduce.
    MAX_DIM = 1280

    def __init__(self, file_path: str):
        self._file_path = file_path
        self._container = av.open(file_path)
        self._video_stream = self._container.streams.video[0]

    def _downscale(self, img: Image.Image) -> Image.Image:
        w, h = img.size
        longest = max(w, h)
        if longest <= self.MAX_DIM:
            return img
        scale = self.MAX_DIM / longest
        return img.resize((max(1, int(w * scale)), max(1, int(h * scale))))

    def get_frame(self, timestamp: float) -> Image.Image | None:
        try:
            pts = int(timestamp / self._video_stream.time_base)
            self._container.seek(pts, stream=self._video_stream)
            # Decode forward from the seek point until we get a frame.
            # Cap the packets we'll consume so we never drain the whole file
            # if a stream stops yielding decodable frames.
            packets_tried = 0
            for packet in self._container.demux(self._video_stream):
                for frame in packet.decode():
                    # Return the frame at (near) native resolution, aspect
                    # ratio preserved. The detector does its own resize; feeding
                    # it a squashed 224x224 thumbnail was destroying accuracy.
                    return self._downscale(frame.to_image())
                packets_tried += 1
                if packets_tried >= 50:
                    break
        except av.AVError as e:
            print(f"[WARNING] Frame extraction failed at {timestamp:.1f}s: {e}")
            return None
        except Exception as e:
            print(f"[WARNING] Unexpected error at {timestamp:.1f}s: {e}")
            return None
        return None

    def get_frame_batch(self, timestamps: list[float]) -> list[tuple[float, Image.Image]]:
        results = []
        for ts in timestamps:
            frame = self.get_frame(ts)
            if frame is not None:
                results.append((ts, frame))
        return results

    def get_duration(self) -> float:
        # Container-level duration (in av.time_base units, i.e. microseconds)
        if self._container.duration:
            return float(self._container.duration) / av.time_base
        # Fallback: stream duration scaled by its own time_base
        stream = self._video_stream
        if stream.duration and stream.time_base:
            return float(stream.duration * stream.time_base)
        # Last resort (common for MKV with no header duration): decode the
        # last packet and read its PTS. Reopen a fresh container so we don't
        # disturb the seek position used for scanning.
        try:
            with av.open(self._file_path) as probe:
                vstream = probe.streams.video[0]
                last_pts = None
                for packet in probe.demux(vstream):
                    if packet.pts is not None:
                        last_pts = packet.pts
                if last_pts is not None and vstream.time_base:
                    return float(last_pts * vstream.time_base)
        except Exception as e:
            print(f"[WARNING] Duration probe failed: {e}")
        return 0.0

    def get_video_info(self) -> dict:
        stream = self._video_stream
        ctx = stream.codec_context
        return {
            'width': ctx.width,
            'height': ctx.height,
            'fps': float(stream.average_rate) if stream.average_rate else 0.0,
            'duration': self.get_duration(),
            'codec': ctx.name,
        }

    def close(self):
        self._container.close()

    def __del__(self):
        try:
            self._container.close()
        except Exception:
            pass
