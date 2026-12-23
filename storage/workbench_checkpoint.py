"""Persist one interrupted Workbench batch without storing customer text."""
import json
import os
from tempfile import NamedTemporaryFile


def load_checkpoint(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    if not isinstance(value, dict) or any(
        len(key) != 64 or any(c not in '0123456789abcdef' for c in key)
        or status not in ('sent', 'skipped', 'pending')
        for key, status in value.items()
    ):
        raise ValueError('经营线索断点格式无效')
    return value


def save_checkpoint(path, value):
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        name = stream.name
        try:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(name, path)
        finally:
            if os.path.exists(name):
                os.unlink(name)
