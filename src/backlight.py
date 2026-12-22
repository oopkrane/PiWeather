"""Optional Linux sysfs backlight; visual dimming remains available everywhere."""
import logging
from pathlib import Path


class Backlight:
    def __init__(self, configured_path):
        self.path = self.original = self.maximum = self.applied = None
        if not configured_path:
            return
        try:
            directory = Path(configured_path).resolve(strict=True)
            if not directory.is_relative_to(Path('/sys/class/backlight').resolve()):
                # sysfs class entries are symlinks into /sys/devices.
                if not directory.is_relative_to(Path('/sys/devices')):
                    raise ValueError('Backlight path must be a sysfs backlight device')
            self.maximum = int((directory/'max_brightness').read_text())
            self.original = int((directory/'brightness').read_text())
            self.path = directory/'brightness'
        except (OSError, ValueError):
            logging.warning('Configured hardware backlight unavailable; using visual dimming')

    def set(self, dim):
        if self.path is None:
            return
        value = max(1, round(self.original*(1-dim)))
        if value == self.applied:
            return
        try:
            self.path.write_text(str(value))
            self.applied = value
        except OSError:
            logging.warning('Backlight permission denied; using visual dimming')
            self.path = None

    def restore(self):
        if self.path is not None and self.original is not None:
            try:self.path.write_text(str(self.original))
            except OSError:pass
