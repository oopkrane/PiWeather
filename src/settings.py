import json
from pathlib import Path

DEFAULTS = dict(location_mode='automatic', manual_location=None, refresh_minutes=15,
                units='metric', theme='night', fullscreen=None, fps=15,
                night_dim=0.25, backlight_path=None)


def load(path, store):
    result = dict(DEFAULTS)
    try:
        config = json.loads(Path(path).read_text(encoding='utf-8'))
        if isinstance(config, dict):
            result.update(config)
    except (OSError, ValueError):
        pass
    saved = store.read('settings', {})
    if isinstance(saved, dict):
        result.update(saved)
    for key, options in [('location_mode', ('automatic', 'manual', 'gps')),
                         ('units', ('metric', 'imperial')), ('theme', ('day', 'night', 'auto'))]:
        if result.get(key) not in options:
            result[key] = DEFAULTS[key]
    for key, low, high in [('refresh_minutes', 5, 120), ('fps', 5, 30), ('night_dim', 0, .8)]:
        try:
            result[key] = max(low, min(high, float(result[key])))
        except (ValueError, TypeError):
            result[key] = DEFAULTS[key]
    if result['fullscreen'] not in (None, True, False):
        result['fullscreen'] = None
    return result
