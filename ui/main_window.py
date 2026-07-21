import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from enum import Enum, auto


class UIState(Enum):
    FILE_PICKER = auto()
    SCANNING = auto()
    READY = auto()


def _fmt_seconds(secs: float) -> str:
    secs = max(0, int(secs))
    h = secs // 3600
    m = (secs % 3600) // 60
    s = secs % 60
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class MainWindow:
    def __init__(self, config, cache):
        self._config = config
        self._cache = cache

        self._root = tk.Tk()
        self._root.title("ContentGuard")
        w = int(config.ui.window_width)
        h = int(config.ui.window_height)
        self._root.geometry(f"{w}x{h}")
        self._root.resizable(False, False)

        self._state = None
        self._file_path: str | None = None
        self._file_hash: str | None = None
        self._timeline = None
        self._scanner = None
        self._controller = None
        self._skip_engine = None
        self._from_cache = False
        self._autoskip_var = tk.BooleanVar(value=True)
        self._is_playing = False

        self._build_ui()
        self.set_state(UIState.FILE_PICKER)

    def _build_ui(self):
        self._root.configure(bg='#1e1e2e')

        # Header
        header = tk.Frame(self._root, bg='#313244', pady=8)
        header.pack(fill='x')
        tk.Label(header, text="ContentGuard", font=('Helvetica', 14, 'bold'),
                 bg='#313244', fg='#cdd6f4').pack()

        # ── FILE PICKER frame ──
        self._frame_picker = tk.Frame(self._root, bg='#1e1e2e')
        tk.Label(self._frame_picker, text="", bg='#1e1e2e').pack(pady=20)
        tk.Button(
            self._frame_picker, text="Open Video File",
            font=('Helvetica', 11), bg='#89b4fa', fg='#1e1e2e',
            activebackground='#74c7ec', relief='flat', padx=16, pady=8,
            command=self._on_open_file
        ).pack()
        tk.Label(self._frame_picker, text="Supports .mp4 and .mkv",
                 font=('Helvetica', 9), bg='#1e1e2e', fg='#6c7086').pack(pady=6)

        # ── SCANNING frame ──
        self._frame_scan = tk.Frame(self._root, bg='#1e1e2e')

        self._scan_filename_lbl = tk.Label(
            self._frame_scan, text="", font=('Helvetica', 10, 'bold'),
            bg='#1e1e2e', fg='#cdd6f4', wraplength=480, anchor='w'
        )
        self._scan_filename_lbl.pack(fill='x', padx=16, pady=(12, 4))

        self._scan_progress = ttk.Progressbar(
            self._frame_scan, orient='horizontal', mode='determinate', length=480
        )
        self._scan_progress.pack(padx=16, pady=4)

        self._scan_pct_lbl = tk.Label(
            self._frame_scan, text="0%", font=('Helvetica', 9),
            bg='#1e1e2e', fg='#a6e3a1'
        )
        self._scan_pct_lbl.pack()

        self._scan_time_lbl = tk.Label(
            self._frame_scan, text="", font=('Helvetica', 9),
            bg='#1e1e2e', fg='#6c7086'
        )
        self._scan_time_lbl.pack()

        sep1 = tk.Frame(self._frame_scan, bg='#313244', height=1)
        sep1.pack(fill='x', padx=16, pady=8)

        tk.Label(self._frame_scan, text="Markers found so far",
                 font=('Helvetica', 9, 'bold'), bg='#1e1e2e', fg='#cdd6f4').pack(padx=16, anchor='w')

        self._scan_marker_list = tk.Text(
            self._frame_scan, height=8, bg='#181825', fg='#cdd6f4',
            font=('Courier', 9), relief='flat', state='disabled', padx=8, pady=4
        )
        self._scan_marker_list.pack(fill='x', padx=16, pady=4)

        tk.Button(
            self._frame_scan, text="Cancel",
            font=('Helvetica', 10), bg='#f38ba8', fg='#1e1e2e',
            activebackground='#eba0ac', relief='flat', padx=12, pady=6,
            command=self._on_cancel_scan
        ).pack(pady=8)

        # ── READY frame ──
        self._frame_ready = tk.Frame(self._root, bg='#1e1e2e')

        self._ready_status_lbl = tk.Label(
            self._frame_ready, text="", font=('Helvetica', 10, 'bold'),
            bg='#1e1e2e', fg='#a6e3a1', wraplength=480, anchor='w'
        )
        self._ready_status_lbl.pack(fill='x', padx=16, pady=(12, 2))

        self._cache_lbl = tk.Label(
            self._frame_ready, text="", font=('Helvetica', 9, 'italic'),
            bg='#1e1e2e', fg='#89dceb'
        )
        self._cache_lbl.pack(padx=16, anchor='w')

        sep2 = tk.Frame(self._frame_ready, bg='#313244', height=1)
        sep2.pack(fill='x', padx=16, pady=6)

        tk.Label(self._frame_ready, text="Detected Markers",
                 font=('Helvetica', 9, 'bold'), bg='#1e1e2e', fg='#cdd6f4').pack(padx=16, anchor='w')

        self._ready_marker_list = tk.Text(
            self._frame_ready, height=10, bg='#181825', fg='#cdd6f4',
            font=('Courier', 9), relief='flat', state='disabled', padx=8, pady=4
        )
        self._ready_marker_list.pack(fill='x', padx=16, pady=4)

        self._ready_count_lbl = tk.Label(
            self._frame_ready, text="", font=('Helvetica', 9),
            bg='#1e1e2e', fg='#6c7086'
        )
        self._ready_count_lbl.pack()

        sep3 = tk.Frame(self._frame_ready, bg='#313244', height=1)
        sep3.pack(fill='x', padx=16, pady=6)

        btn_row = tk.Frame(self._frame_ready, bg='#1e1e2e')
        btn_row.pack(pady=4)

        self._play_btn = tk.Button(
            btn_row, text="Play",
            font=('Helvetica', 11, 'bold'), bg='#a6e3a1', fg='#1e1e2e',
            activebackground='#94e2d5', relief='flat', padx=16, pady=8,
            command=self._on_play
        )
        self._play_btn.pack(side='left', padx=6)

        self._autoskip_chk = tk.Checkbutton(
            btn_row, text="Auto-skip ON",
            variable=self._autoskip_var,
            font=('Helvetica', 10), bg='#1e1e2e', fg='#cdd6f4',
            selectcolor='#313244', activebackground='#1e1e2e',
            command=self._on_autoskip_toggle
        )
        self._autoskip_chk.pack(side='left', padx=6)
        self._autoskip_chk.configure(state='disabled')

        btn_row2 = tk.Frame(self._frame_ready, bg='#1e1e2e')
        btn_row2.pack(pady=2)

        tk.Button(
            btn_row2, text="Open Different File",
            font=('Helvetica', 9), bg='#45475a', fg='#cdd6f4',
            activebackground='#585b70', relief='flat', padx=10, pady=4,
            command=self._on_open_file
        ).pack(side='left', padx=4)

        tk.Button(
            btn_row2, text="Clear Cache for This File",
            font=('Helvetica', 9), bg='#45475a', fg='#cdd6f4',
            activebackground='#585b70', relief='flat', padx=10, pady=4,
            command=self._on_clear_cache
        ).pack(side='left', padx=4)

        btn_row3 = tk.Frame(self._frame_ready, bg='#1e1e2e')
        btn_row3.pack(pady=(2, 6))

        self._export_btn = tk.Button(
            btn_row3, text="Export Timestamps (.txt)",
            font=('Helvetica', 9), bg='#45475a', fg='#cdd6f4',
            activebackground='#585b70', relief='flat', padx=10, pady=4,
            command=self._on_export
        )
        self._export_btn.pack(side='left', padx=4)

        self._import_btn = tk.Button(
            btn_row3, text="Import Timestamps (.txt)",
            font=('Helvetica', 9), bg='#45475a', fg='#cdd6f4',
            activebackground='#585b70', relief='flat', padx=10, pady=4,
            command=self._on_import
        )
        self._import_btn.pack(side='left', padx=4)

    # ── State transitions ──

    def set_state(self, state: UIState, **kwargs):
        self._frame_picker.pack_forget()
        self._frame_scan.pack_forget()
        self._frame_ready.pack_forget()

        self._state = state

        if state == UIState.FILE_PICKER:
            self._frame_picker.pack(fill='both', expand=True)

        elif state == UIState.SCANNING:
            # NOTE: do NOT touch self._scanner here. The caller (_on_open_file)
            # has already created and started it. Reading a 'scanner' kwarg and
            # assigning it would clobber the live scanner with None.
            fname = os.path.basename(self._file_path or '')
            self._scan_filename_lbl.config(text=f"Scanning: {fname}")
            self._scan_progress['value'] = 0
            self._scan_pct_lbl.config(text="0%")
            self._scan_time_lbl.config(text="")
            self._clear_text(self._scan_marker_list)
            self._frame_scan.pack(fill='both', expand=True)
            self._root.after(1000, self._poll_scan)

        elif state == UIState.READY:
            self._from_cache = kwargs.get('from_cache', False)
            fname = os.path.basename(self._file_path or '')
            self._ready_status_lbl.config(text=f"Scan complete — {fname}")
            self._cache_lbl.config(text="(Loaded from cache)" if self._from_cache else "")
            self._autoskip_chk.configure(state='disabled')
            self._autoskip_var.set(True)
            self._play_btn.config(state='normal')
            self._update_ready_markers()
            self._frame_ready.pack(fill='both', expand=True)

    # ── File open ──

    def _on_open_file(self):
        path = filedialog.askopenfilename(
            title="Select Video File",
            filetypes=[("Video files", "*.mp4 *.mkv"), ("All files", "*.*")]
        )
        if not path:
            return

        if not os.path.exists(path):
            messagebox.showerror("File Not Found", f"Cannot find: {path}")
            return

        self._file_path = path
        self._timeline = None
        self._scanner = None

        try:
            self._file_hash = self._cache.compute_hash(path)
            cached = self._cache.get(self._file_hash)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to read file: {e}")
            self.set_state(UIState.FILE_PICKER)
            return

        if cached:
            self._timeline = cached
            self.set_state(UIState.READY, from_cache=True)
            return

        # Start scan
        from scanner.timeline import TimelineStore
        from scanner.scan_worker import ScanWorker

        self._timeline = TimelineStore()
        try:
            self._scanner = ScanWorker(path, self._timeline, self._config)
            self._scanner.start()
        except RuntimeError as e:
            messagebox.showerror("Classifier Error", str(e))
            self.set_state(UIState.FILE_PICKER)
            return

        self.set_state(UIState.SCANNING)

    # ── Scan polling ──

    def _poll_scan(self):
        # Single polling loop for the whole scanning phase: updates progress,
        # the marker list, and detects completion. Bails only if we've left
        # the scanning state (e.g. user cancelled).
        if self._state != UIState.SCANNING or self._scanner is None:
            return

        progress = self._scanner.get_progress()
        scan_head = self._scanner.get_scan_head()

        self._scan_progress['value'] = progress * 100
        self._scan_pct_lbl.config(text=f"{int(progress * 100)}%")
        self._scan_time_lbl.config(text=_fmt_seconds(scan_head))
        self._render_markers(self._scan_marker_list, self._timeline.get_markers(), last_skip=None)

        if self._scanner.is_done():
            err = self._scanner.get_error()
            if err:
                messagebox.showerror("Scan Error", f"Scanner failed: {err}")
                self.set_state(UIState.FILE_PICKER)
                return
            try:
                self._cache.save(self._file_hash, self._timeline)
            except Exception as e:
                print(f"[WARNING] Failed to save cache: {e}")
            self.set_state(UIState.READY)
            return

        self._root.after(1000, self._poll_scan)

    # ── Cancel scan ──

    def _on_cancel_scan(self):
        if self._scanner:
            self._scanner.stop()
            self._scanner = None
        self._timeline = None
        self.set_state(UIState.FILE_PICKER)

    # ── Ready state ──

    def _update_ready_markers(self):
        if self._timeline is None:
            return
        markers = self._timeline.get_markers()
        last_skip = self._skip_engine.get_last_skip() if self._skip_engine else None
        self._render_markers(self._ready_marker_list, markers, last_skip=last_skip)
        count = len(markers)
        self._ready_count_lbl.config(
            text=f"{count} scene{'s' if count != 1 else ''} will be auto-skipped"
        )
        if self._is_playing:
            self._root.after(1000, self._update_ready_markers)

    # ── Play ──

    def _on_play(self):
        if self._file_path is None or self._timeline is None:
            return

        from player.mpv_controller import MPVController
        from player.skip_engine import SkipEngine

        try:
            self._controller = MPVController()
        except RuntimeError as e:
            messagebox.showerror("MPV Error", str(e))
            return

        self._skip_engine = SkipEngine(self._controller, self._timeline, self._config)
        self._skip_engine.set_enabled(self._autoskip_var.get())

        self._controller.on_end_of_file(self._on_playback_ended)

        try:
            self._controller.open(self._file_path)
        except Exception as e:
            messagebox.showerror("Playback Error", f"Failed to open file: {e}")
            return

        self._skip_engine.start()
        self._controller.play()

        self._is_playing = True
        self._play_btn.config(state='disabled')
        self._import_btn.config(state='disabled')
        self._autoskip_chk.configure(state='normal')
        self._root.after(1000, self._update_ready_markers)

    def _on_playback_ended(self):
        self._root.after(0, self._playback_cleanup)

    def _playback_cleanup(self):
        self._is_playing = False
        if self._skip_engine:
            self._skip_engine.stop()
            self._skip_engine = None
        if self._controller:
            self._controller.quit()
            self._controller = None
        self._play_btn.config(state='normal')
        self._import_btn.config(state='normal')
        self._autoskip_chk.configure(state='disabled')
        self._update_ready_markers()

    def _on_autoskip_toggle(self):
        if self._skip_engine:
            self._skip_engine.set_enabled(self._autoskip_var.get())

    # ── Cache clear ──

    def _on_clear_cache(self):
        if self._file_hash:
            self._cache.delete(self._file_hash)
            messagebox.showinfo("Cache Cleared", "Cache entry removed. Next open will re-scan.")

    # ── Export / import timestamps ──

    def _on_export(self):
        if self._timeline is None:
            return
        base = os.path.splitext(os.path.basename(self._file_path or 'timestamps'))[0]
        path = filedialog.asksaveasfilename(
            title="Export Timestamps",
            defaultextension=".txt",
            initialfile=f"{base}.markers.txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(self._timeline.to_txt(source_name=os.path.basename(self._file_path or '')))
        except Exception as e:
            messagebox.showerror("Export Failed", f"Could not write file:\n{e}")
            return
        count = len(self._timeline.get_markers())
        messagebox.showinfo(
            "Export Complete",
            f"Exported {count} marker{'s' if count != 1 else ''} to:\n{path}\n\n"
            "Edit the file, then use Import to load your changes."
        )

    def _on_import(self):
        # The timeline is frozen during playback; require it stopped first.
        if self._is_playing:
            messagebox.showinfo(
                "Playback in Progress",
                "Close the video / stop playback before importing timestamps."
            )
            return

        path = filedialog.askopenfilename(
            title="Import Timestamps",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            with open(path, encoding='utf-8') as f:
                text = f.read()
        except Exception as e:
            messagebox.showerror("Import Failed", f"Could not read file:\n{e}")
            return

        from scanner.timeline import TimelineStore
        store, errors = TimelineStore.from_txt(text)
        count = len(store)

        if count == 0:
            detail = "\n".join(errors[:10]) if errors else "The file contained no marker lines."
            messagebox.showerror("Import Failed", f"No valid markers found.\n\n{detail}")
            return

        self._timeline = store
        # Persist the curated list so playback and future opens use it.
        try:
            if self._file_hash:
                self._cache.save(self._file_hash, self._timeline)
        except Exception as e:
            print(f"[WARNING] Failed to save imported timeline to cache: {e}")

        self._from_cache = False
        self._cache_lbl.config(text="(Imported from file)")
        self._update_ready_markers()

        msg = f"Imported {count} marker{'s' if count != 1 else ''}."
        if errors:
            msg += (f"\n\nSkipped {len(errors)} invalid line"
                    f"{'s' if len(errors) != 1 else ''}:\n" + "\n".join(errors[:8]))
            if len(errors) > 8:
                msg += f"\n… and {len(errors) - 8} more."
        messagebox.showinfo("Import Complete", msg)

    # ── Helpers ──

    def _clear_text(self, widget: tk.Text):
        widget.config(state='normal')
        widget.delete('1.0', 'end')
        widget.config(state='disabled')

    def _render_markers(self, widget: tk.Text, markers, last_skip):
        widget.config(state='normal')
        widget.delete('1.0', 'end')
        if not markers:
            widget.insert('end', "  No markers detected yet.\n")
        for m in markers:
            prefix = ">> " if last_skip and last_skip[0] == m.start else " * "
            line = f"{prefix}{_fmt_seconds(m.start)} -> {_fmt_seconds(m.end)}  (conf: {m.confidence:.2f})\n"
            widget.insert('end', line)
        widget.config(state='disabled')

    def run(self):
        self._root.mainloop()
