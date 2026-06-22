import configparser
import os
from pathlib import Path


class _Section:
    def __init__(self, section: configparser.SectionProxy):
        self._section = section

    def __getattr__(self, name: str):
        try:
            val = self._section[name]
        except KeyError:
            raise AttributeError(f"No config key '{name}'")
        # Try numeric coercion
        try:
            if '.' in val:
                return float(val)
            return int(val)
        except ValueError:
            return val


class _Config:
    def __init__(self, path: str):
        self._parser = configparser.ConfigParser()
        self._parser.read(path)

    def __getattr__(self, name: str):
        if name.startswith('_'):
            raise AttributeError(name)
        try:
            return _Section(self._parser[name])
        except KeyError:
            raise AttributeError(f"No config section '{name}'")


def load_config(path: str = None) -> _Config:
    if path is None:
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config.ini')
    return _Config(path)


CONFIG = load_config()
