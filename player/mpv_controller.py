import os
import sys


def _register_libmpv_search_paths():
    """Make sure the directory holding libmpv-2.dll is discoverable before
    `import mpv` runs. On Windows, python-mpv loads the DLL via ctypes at import
    time and only searches %PATH% (plus Python 3.8+ DLL directories), so we add
    likely locations here. Drop libmpv-2.dll into the project's `lib/` folder and
    it will be found with no manual PATH editing."""
    if sys.platform != 'win32':
        return

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.environ.get('CONTENTGUARD_MPV_DIR', ''),  # user override
        r'E:\MPVPlayer',                       # local mpv install (libmpv-2.dll)
        os.path.join(project_root, 'lib'),     # bundled DLL location
        project_root,                          # DLL dropped in project root
        r'C:\Program Files\mpv',
        r'C:\Program Files\mpv-dev',
    ]
    for d in candidates:
        if os.path.isdir(d):
            # Prepend to PATH so ctypes' LoadLibrary can find the DLL...
            os.environ['PATH'] = d + os.pathsep + os.environ.get('PATH', '')
            # ...and register as an explicit DLL directory (Python 3.8+ on Win).
            try:
                os.add_dll_directory(d)
            except (AttributeError, OSError):
                pass


class MPVController:
    def __init__(self):
        _register_libmpv_search_paths()
        try:
            import mpv
            self._mpv = mpv
        except (ImportError, OSError) as e:
            raise RuntimeError(
                "MPV playback library (libmpv) not found.\n\n"
                "python-mpv needs the libmpv DLL, which is separate from mpv.exe:\n"
                "  1. Download the 'mpv-dev' build (NOT the player build) from "
                "https://sourceforge.net/projects/mpv-player-windows/files/libmpv/\n"
                "  2. Extract it and copy 'libmpv-2.dll' into the project's 'lib' folder:\n"
                f"     {os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib')}\n"
                "  3. Restart the app.\n\n"
                f"(Underlying error: {e})"
            )
        self._player = None
        self._eof_callbacks: list = []
        self._file_path: str | None = None

    def _ensure_player(self):
        if self._player is None:
            # osc / input bindings: when libmpv is driven via python-mpv it comes
            # up as a bare video surface with no on-screen controller and no
            # keyboard shortcuts. Turn them on so the user gets the familiar MPV
            # UI (hover-to-show progress bar, play/pause, seek, volume) plus the
            # default keybindings (space, arrows, f for fullscreen, etc.).
            self._player = self._mpv.MPV(
                log_handler=print,
                loglevel='error',
                osc=True,                     # on-screen controller (progress bar etc.)
                input_default_bindings=True,  # enable default keyboard shortcuts
                input_vo_keyboard=True,       # route keyboard input to the video window
            )
            self._player.keep_open = True
            if sys.platform == 'win32':
                try:
                    self._player['vo'] = 'gpu'
                except Exception:
                    pass

            @self._player.event_callback('end-file')
            def on_end(event):
                for cb in self._eof_callbacks:
                    try:
                        cb()
                    except Exception as e:
                        print(f"[WARNING] EOF callback error: {e}")

    def open(self, file_path: str) -> None:
        self._ensure_player()
        self._file_path = file_path
        self._player.play(file_path)

    def play(self) -> None:
        if self._player:
            self._player.pause = False

    def pause(self) -> None:
        if self._player:
            self._player.pause = True

    def seek(self, seconds: float) -> None:
        if self._player:
            try:
                self._player.seek(seconds, reference='absolute')
            except Exception as e:
                print(f"[WARNING] Seek failed: {e}")

    def get_position(self) -> float | None:
        if self._player is None:
            return None
        try:
            pos = self._player.time_pos
            return float(pos) if pos is not None else None
        except Exception:
            return None

    def get_duration(self) -> float | None:
        if self._player is None:
            return None
        try:
            dur = self._player.duration
            return float(dur) if dur is not None else None
        except Exception:
            return None

    def quit(self) -> None:
        if self._player:
            try:
                self._player.quit()
            except Exception:
                pass
            self._player = None

    def on_end_of_file(self, callback) -> None:
        self._eof_callbacks.append(callback)
