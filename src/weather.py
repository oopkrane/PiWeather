from datetime import datetime, timedelta, timezone
import math
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

CURRENT = 'temperature_2m,apparent_temperature,relative_humidity_2m,pressure_msl,wind_speed_10m,wind_direction_10m,wind_gusts_10m,precipitation,weather_code,is_day'
HOURLY = 'temperature_2m,precipitation,precipitation_probability,wind_speed_10m,wind_gusts_10m,uv_index'
DAILY = 'weather_code,temperature_2m_min,temperature_2m_max,precipitation_sum,precipitation_probability_max,wind_speed_10m_max,uv_index_max,sunrise,sunset'


def zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return timezone.utc


def local_now(name):
    return datetime.now(zone(name))


def rows(section):
    if not isinstance(section, dict):
        return []
    times = section.get('time', [])
    if not isinstance(times, list):
        return []
    return [dict(time=t, **{k: v[i] if i < len(v) else None for k, v in section.items()
                          if k != 'time' and isinstance(v, list)}) for i, t in enumerate(times)]


def parse(payload, location):
    current = payload.get('current')
    if not isinstance(current, dict) or current.get('temperature_2m') is None:
        raise ValueError('Forecast has no current temperature')
    if not isinstance(current['temperature_2m'], (float, int)) or not math.isfinite(current['temperature_2m']):
        raise ValueError('Invalid current temperature')
    return dict(current=current, hourly=rows(payload.get('hourly', {})), daily=rows(payload.get('daily', {})),
                timezone=payload.get('timezone') or location['timezone'], location=location,
                fetched_at=datetime.now(timezone.utc).isoformat())


def cached(value):
    """Reject structurally invalid cache files instead of crashing the renderer."""
    from .location import validate
    try:
        if not isinstance(value, dict) or not isinstance(value['current'], dict):
            return None
        validate(value['location'])
        if not isinstance(value['timezone'], str):
            return None
        datetime.fromisoformat(value['fetched_at'])
        for section in ('hourly', 'daily'):
            if not isinstance(value[section], list):return None
            for row in value[section]:
                datetime.fromisoformat(row['time'])
                for key, item in row.items():
                    if key not in ('time', 'sunrise', 'sunset') and item is not None:
                        if not isinstance(item,(int,float)) or not math.isfinite(item):return None
        for key,item in value['current'].items():
            if key not in ('time', 'interval') and item is not None:
                if not isinstance(item,(int,float)) or not math.isfinite(item):return None
        return value
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def fetch(session, location):
    response = session.get('https://api.open-meteo.com/v1/forecast', params={
        'latitude': location['latitude'], 'longitude': location['longitude'], 'timezone': 'auto',
        'current': CURRENT, 'hourly': HOURLY, 'daily': DAILY, 'forecast_days': 7,
        'temperature_unit': 'celsius', 'wind_speed_unit': 'kmh', 'precipitation_unit': 'mm'}, timeout=(5, 20))
    response.raise_for_status()
    return parse(response.json(), location)


def outdated(data, minutes):
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(data['fetched_at'])).total_seconds() > minutes * 60
    except (KeyError, ValueError, TypeError):
        return True


def convert(value, kind, units):
    if value is None:
        return None
    if units == 'imperial':
        return value * 9 / 5 + 32 if kind == 'temp' else value / 25.4 if kind == 'rain' else value / 1.609344 if kind == 'wind' else value
    return value


def compass(value):
    return '—' if value is None else ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][int((value + 22.5) % 360 // 45)]


def condition(code):
    if code is None: return 'Unavailable'
    if code == 0: return 'Clear sky'
    if code <= 3: return 'Partly cloudy' if code < 3 else 'Overcast'
    if code <= 48: return 'Fog'
    if code <= 57: return 'Drizzle'
    if code <= 67: return 'Rain'
    if code <= 77: return 'Snow'
    if code <= 82: return 'Rain showers'
    if code <= 86: return 'Snow showers'
    return 'Thunderstorm'


def demo():
    from .location import DEFAULT
    now = local_now(DEFAULT['timezone']).replace(minute=0, second=0, microsecond=0)
    hourly = [dict(time=(now + timedelta(hours=i)).isoformat(), temperature_2m=21 + 5 * math.sin(i / 4),
                   precipitation=round(max(0, math.sin(i / 3)) * .8, 1), precipitation_probability=(i * 7) % 80,
                   wind_speed_10m=15 + i % 8, wind_gusts_10m=24 + i % 12, uv_index=max(0, 6-i)) for i in range(48)]
    daily = [dict(time=(now + timedelta(days=i)).date().isoformat(), weather_code=[1, 3, 61, 2, 0, 80, 1][i],
                  temperature_2m_min=14+i%3, temperature_2m_max=25+i%4, precipitation_sum=i*.6,
                  precipitation_probability_max=i*12, wind_speed_10m_max=22+i, uv_index_max=7,
                  sunrise=now.replace(hour=5, minute=35).isoformat(), sunset=now.replace(hour=19, minute=55).isoformat()) for i in range(7)]
    return dict(current=dict(temperature_2m=24, apparent_temperature=23, relative_humidity_2m=62, pressure_msl=1015,
                            wind_speed_10m=18, wind_direction_10m=225, wind_gusts_10m=29, precipitation=0, weather_code=1, is_day=1),
                hourly=hourly, daily=daily, timezone=DEFAULT['timezone'], location=dict(DEFAULT),
                fetched_at=datetime.now(timezone.utc).isoformat())
