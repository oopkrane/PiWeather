"""Small atomic JSON stores. No IP addresses are persisted."""
import json
import os
from pathlib import Path


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def read(self, name, default=None):
        try:
            return json.loads((self.root / (name + '.json')).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return default

    def write(self, name, value):
        target = self.root / (name + '.json')
        temp = target.with_suffix('.tmp')
        with temp.open('w', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, target)
