import os
import sys

# Force UTF-8 for console output so log lines containing non-ASCII characters
# (filenames, MPV messages, arrows in marker logs) don't crash with
# UnicodeEncodeError on a Windows cp1252 console.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, ValueError):
        pass

# Ensure project root is on the path
sys.path.insert(0, os.path.dirname(__file__))

from utils.config import load_config
from db.cache import ScanCache
from ui.main_window import MainWindow


def main():
    config = load_config(os.path.join(os.path.dirname(__file__), 'config.ini'))
    cache = ScanCache()
    window = MainWindow(config, cache)
    window.run()


if __name__ == '__main__':
    main()
