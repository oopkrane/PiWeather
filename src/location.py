import math
import requests

DEFAULT = dict(latitude=-33.884, longitude=18.699, city='Brackenfell',
               region='Western Cape', country='South Africa', timezone='Africa/Johannesburg', source='default')


def validate(data, source=None):
    lat, lon = float(data['latitude']), float(data['longitude'])
    if not math.isfinite(lat) or not math.isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError('Coordinates must be within ±90 latitude and ±180 longitude')
    return dict(latitude=lat, longitude=lon, city=str(data.get('city') or data.get('name') or 'Selected location'),
                region=str(data.get('region') or data.get('admin1') or ''), country=str(data.get('country') or ''),
                timezone=str(data.get('timezone') or 'UTC'), source=source or data.get('source', 'manual'))


def detect(session):
    response = session.get('https://get.geojs.io/v1/ip/geo.json', timeout=(5, 12))
    response.raise_for_status()
    return validate(response.json(), 'approximate')


def resolve(settings, store, session, force=False):
    if settings['location_mode'] == 'manual' and not force:
        try:
            return validate(settings['manual_location'], 'manual')
        except (ValueError, TypeError, KeyError):
            return fallback(store)
    if settings['location_mode'] == 'gps' and not force:
        # GPS is explicitly reserved; never claim a cached IP position is GPS-derived.
        return fallback(store)
    try:
        location = detect(session)
        store.write('location', location)
        return location
    except (ValueError, KeyError, TypeError, OSError, requests.RequestException):
        return fallback(store)


def fallback(store):
    try:
        return validate(store.read('location', DEFAULT))
    except (ValueError, KeyError, TypeError):
        return dict(DEFAULT)


def search(session, query):
    response = session.get('https://geocoding-api.open-meteo.com/v1/search',
                           params={'name': query, 'count': 5, 'language': 'en', 'format': 'json'}, timeout=(5, 12))
    response.raise_for_status()
    return [validate(row, 'manual') for row in response.json().get('results', [])]
