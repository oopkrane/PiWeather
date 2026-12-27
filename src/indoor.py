"""Local CPU-based ambient estimate; coefficients require enclosure calibration."""
from collections import deque
from datetime import datetime, timezone
import math
from pathlib import Path
import statistics
import threading
import time
import psutil

DEFAULTS = dict(base_offset=17.0, load_coefficient=.22,
                calibration_adjustment=0.0, last_calibration=None, readings=[])


def sensors():
    # Never substitute a desktop CPU sensor for the Pi's thermal sensor.
    temp = float(Path('/sys/class/thermal/thermal_zone0/temp').read_text()) / 1000
    usage = psutil.cpu_percent(interval=None)
    freq = psutil.cpu_freq()
    try:
        fans = psutil.sensors_fans()
        fan = next((f.current for group in fans.values() for f in group), None)
    except (AttributeError, OSError):
        fan = None
    if fan is None:
        for path in Path('/sys/class/hwmon').glob('hwmon*/fan1_input'):
            try:
                fan = float(path.read_text()); break
            except (OSError, ValueError):
                pass
    return dict(cpu=temp, usage=usage, frequency=freq.current if freq else None, fan=fan)


class IndoorTemperature:
    def __init__(self, store, reader=sensors, start=True):
        self.store, self.reader = store, reader
        self.lock = threading.RLock()
        self.samples = deque(maxlen=31)
        self.available = False
        self.started = time.monotonic()
        self.model = dict(DEFAULTS, readings=[])
        saved = store.read('indoor', {})
        if isinstance(saved, dict):
            for key in ('base_offset', 'load_coefficient', 'calibration_adjustment'):
                value = saved.get(key)
                if isinstance(value, (int, float)) and math.isfinite(value):
                    self.model[key] = value
            self.model['last_calibration'] = saved.get('last_calibration')
            self.model['readings'] = [r for r in saved.get('readings', []) if isinstance(r, dict)][-100:] if isinstance(saved.get('readings'), list) else []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True, name='indoor-temperature')
        if start:
            self.thread.start()

    def sample(self, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            try:
                row = self.reader()
                if not all(math.isfinite(row[k]) for k in ('cpu', 'usage')):
                    raise ValueError('Invalid sensor reading')
                self.samples.append(dict(row, time=now))
                self.available = True
            except (OSError, ValueError, RuntimeError, AttributeError, psutil.Error):
                self.available = False
                self.samples.clear()
            while self.samples and now - self.samples[0]['time'] > 300:
                self.samples.popleft()

    def snapshot(self):
        with self.lock:
            result = dict(status='Unavailable' if not self.available else 'Initialising', estimate=None,
                          adjustment=self.model['calibration_adjustment'], last_calibration=self.model['last_calibration'])
            if not self.samples:
                return result
            rows = list(self.samples)
            cpu = statistics.mean(r['cpu'] for r in rows)
            usage = statistics.mean(r['usage'] for r in rows)
            ready = len(rows) >= 6 and rows[-1]['time'] - rows[0]['time'] >= 50
            # Compare 30-second averages rather than individual 10-second samples.
            # A brief UI/network spike should not invalidate five minutes of data.
            windows = [rows[i:i+3] for i in range(max(0, len(rows)-2))]
            cpu_levels = [statistics.mean(r['cpu'] for r in w) for w in windows]
            load_levels = [statistics.mean(r['usage'] for r in w) for w in windows]
            cpu_swing = max(cpu_levels)-min(cpu_levels) if cpu_levels else 0
            load_swing = max(load_levels)-min(load_levels) if load_levels else 0
            stable = cpu_swing <= 3 and load_swing <= 20
            raw = cpu - self.model['base_offset'] - usage*self.model['load_coefficient']
            result.update(cpu=rows[-1]['cpu'], average_cpu=cpu, usage=usage,
                          frequency=rows[-1]['frequency'], fan=rows[-1]['fan'], stable=stable,
                          cpu_swing=cpu_swing, load_swing=load_swing,
                          raw=raw, status='Ready' if ready and self.available else result['status'],
                          estimate=raw+self.model['calibration_adjustment'] if ready and self.available else None)
            return result

    def calibrate(self, actual):
        if not math.isfinite(actual) or not -20 <= actual <= 60:
            raise ValueError('Enter an actual temperature between -20 and 60 C')
        with self.lock:
            state = self.snapshot()
            if state['estimate'] is None:
                raise ValueError('Wait for at least one minute of monitoring data')
            if not state['stable']:
                raise ValueError(f"Conditions changing: CPU swing {state['cpu_swing']:.1f} C, load {state['load_swing']:.0f}%. Retry in 5 min")
            stamp = datetime.now(timezone.utc).isoformat()
            reading = dict(actual=actual, cpu=state['average_cpu'], usage=state['usage'],
                           fan=state['fan'], frequency=state['frequency'], timestamp=stamp)
            model = dict(self.model, readings=(self.model['readings']+[reading])[-100:], last_calibration=stamp)
            # Fit CPU minus actual ambient against load, using varied stable readings.
            rows = model['readings']
            if len(rows) >= 5:
                try:
                    xs = [r['usage'] for r in rows]
                    ys = [r['cpu']-r['actual'] for r in rows]
                    if max(xs)-min(xs) >= 20:
                        slope, intercept = statistics.linear_regression(xs, ys)
                        rmse = math.sqrt(statistics.mean((y-intercept-slope*x)**2 for x,y in zip(xs,ys)))
                        if 0 <= slope <= 1 and 0 <= intercept <= 50 and rmse <= 1.5:
                            model.update(base_offset=intercept, load_coefficient=slope)
                except (KeyError, TypeError, ValueError, statistics.StatisticsError):
                    pass
            raw = state['average_cpu']-model['base_offset']-state['usage']*model['load_coefficient']
            model['calibration_adjustment'] = actual-raw
            self.store.write('indoor', model)
            self.model = model
            return 'Calibration saved' + ('; allow 15 minutes to stabilise' if time.monotonic()-self.started < 900 else '')

    def reset(self):
        with self.lock:
            model = dict(DEFAULTS, readings=[])
            self.store.write('indoor', model)
            self.model = model

    def run(self):
        while not self.stop.is_set():
            self.sample()
            self.stop.wait(10)

    def close(self):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join(timeout=1)
