"""Single network worker; UI and worker communicate through bounded queues."""
import logging
import queue
import threading
import time
import requests
from . import location, weather
from .indoor import IndoorTemperature


class Service:
    def __init__(self, settings, store, demo=False):
        self.store, self.demo = store, demo
        self.indoor = IndoorTemperature(store)
        self.commands = queue.Queue(maxsize=12)
        self.results = queue.Queue(maxsize=20)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, args=(dict(settings),), daemon=True, name='weather-network')
        self.thread.start()

    def send(self, command, value=None):
        try:
            self.commands.put_nowait((command, value))
        except queue.Full:
            pass

    def emit(self, kind, value):
        try:
            self.results.put_nowait((kind, value))
        except queue.Full:
            pass

    def run(self, settings):
        session = requests.Session()
        session.headers['User-Agent'] = 'PiWeather/1.0'
        due, retry, selected = 0, 5, None
        force = False
        try:
            while not self.stop.is_set():
                try:
                    command, value = self.commands.get(timeout=.2)
                    if command == 'search':
                        try:
                            self.emit('search', location.search(session, value))
                        except Exception as error:
                            self.emit('error', 'City search unavailable; please retry')
                            logging.warning('Search failed: %s', type(error).__name__)
                        continue
                    if command == 'settings':
                        settings, selected, due = value, None, 0
                    elif command == 'detect':
                        force, selected, due = True, None, 0
                    elif command == 'refresh':
                        due = 0
                except queue.Empty:
                    pass
                if time.monotonic() < due:
                    continue
                if self.demo:
                    data = weather.demo()
                    if settings['location_mode'] == 'manual' and settings.get('manual_location'):
                        data['location'] = location.validate(settings['manual_location'], 'manual')
                        data['timezone'] = data['location']['timezone']
                    self.emit('weather', data)
                    self.emit('online', None)
                    due = time.monotonic() + settings['refresh_minutes'] * 60
                    continue
                try:
                    if selected is None:
                        selected = location.resolve(settings, self.store, session, force)
                        force = False
                        self.emit('location', selected)
                    data = weather.fetch(session, selected)
                    self.store.write('forecast', data)
                    logging.info('Forecast refreshed successfully')
                    self.emit('weather', data)
                    self.emit('online', None)
                    retry = 5
                    due = time.monotonic() + settings['refresh_minutes'] * 60
                except Exception as error:
                    logging.warning('Weather update failed: %s', type(error).__name__)
                    self.emit('offline', 'Waiting for internet / weather service')
                    # Retry automatic geolocation as well as weather after startup failure.
                    if settings['location_mode'] == 'automatic' and selected and selected['source'] == 'default':
                        selected = None
                    due = time.monotonic() + retry
                    retry = min(300, retry * 2)
        finally:
            session.close()

    def close(self):
        self.stop.set()
        self.indoor.close()
        self.thread.join(timeout=1)
