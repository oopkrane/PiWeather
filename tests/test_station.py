import os
os.environ['SDL_VIDEODRIVER']='dummy'
os.environ['SDL_AUDIODRIVER']='dummy'
from datetime import datetime, timezone
from unittest.mock import Mock
import queue
import pytest
import requests
from src.cache import Store
from src import location, weather, settings


def session(payload):
    client=Mock()
    client.get.return_value.json.return_value=payload
    return client


def test_detection_does_not_save_ip(tmp_path):
    store=Store(tmp_path)
    client=session(dict(location.DEFAULT,ip='private-test-value'))
    result=location.resolve(settings.DEFAULTS,store,client)
    assert result['source']=='approximate'
    assert 'ip' not in result
    assert 'private-test-value' not in (tmp_path/'location.json').read_text()


def test_manual_override(tmp_path):
    client=Mock()
    result=location.resolve(dict(settings.DEFAULTS,location_mode='manual',manual_location=location.DEFAULT),Store(tmp_path),client)
    assert result['source']=='manual'
    client.get.assert_not_called()


@pytest.mark.parametrize('coords',[(91,0),(0,181),(float('nan'),0),(float('inf'),0)])
def test_invalid_coordinates(coords):
    with pytest.raises(ValueError):location.validate(dict(latitude=coords[0],longitude=coords[1]))


def test_failed_lookup_cached_and_default(tmp_path):
    client=Mock();client.get.side_effect=requests.ConnectionError()
    store=Store(tmp_path)
    assert location.resolve(settings.DEFAULTS,store,client)==location.DEFAULT
    saved=dict(location.DEFAULT,city='Saved city')
    store.write('location',saved)
    assert location.resolve(settings.DEFAULTS,store,client)['city']=='Saved city'


def test_parse_and_missing_values():
    parsed=weather.parse(dict(current={'temperature_2m':21},hourly={'time':['2026-12-22T12:00','2026-12-22T13:00'],'precipitation':[None]}),location.DEFAULT)
    assert parsed['current']['temperature_2m']==21
    assert parsed['hourly'][1]['precipitation'] is None
    assert parsed['daily']==[]
    with pytest.raises(ValueError):weather.parse({},location.DEFAULT)
    with pytest.raises(ValueError):weather.parse({'current':{'temperature_2m':float('nan')}},location.DEFAULT)


def test_forecast_request():
    client=session({'current':{'temperature_2m':21}})
    weather.fetch(client,location.DEFAULT)
    params=client.get.call_args.kwargs['params']
    assert params['timezone']=='auto'
    assert params['forecast_days']==7
    assert 'uv_index' in params['hourly']


def test_cache_offline_and_corrupt(tmp_path):
    store=Store(tmp_path);data=weather.demo();store.write('forecast',data)
    assert store.read('forecast')==data
    assert not weather.outdated(data,15)
    data['fetched_at']='2000-01-01T00:00:00+00:00'
    assert weather.outdated(data,15)
    (tmp_path/'forecast.json').write_text('{bad')
    assert store.read('forecast') is None


def test_conversions_timezone():
    assert weather.convert(0,'temp','imperial')==32
    assert weather.convert(25.4,'rain','imperial')==pytest.approx(1)
    assert weather.convert(1.609344,'wind','imperial')==pytest.approx(1)
    assert weather.convert(None,'temp','imperial') is None
    stamp=datetime(2026,12,22,0,tzinfo=timezone.utc)
    assert stamp.astimezone(weather.zone('Africa/Johannesburg')).hour==2
    assert stamp.astimezone(weather.zone('America/New_York')).day==21
    assert weather.zone('invalid')==timezone.utc


def test_search():
    result=location.search(session({'results':[dict(location.DEFAULT,name='Cape Town')]}),'Cape Town')
    assert result[0]['source']=='manual'


def test_all_screens_and_controls(tmp_path):
    import pygame
    from src.display import Display
    service=Mock();service.results=queue.Queue()
    service.indoor.snapshot.return_value=dict(status='Unavailable', estimate=None)
    store=Store(tmp_path)
    ui=Display(dict(settings.DEFAULTS,fullscreen=False),store,service,True)
    artifacts=tmp_path/'screens';artifacts.mkdir()
    for theme in ['day','night','auto']:
        ui.settings['theme']=theme
        for page in range(4):
            ui.nav.page=page;ui.render()
            assert ui.screen.get_size()==(800,480)
            for rect,_ in ui.buttons:assert ui.screen.get_rect().contains(rect)
            pygame.image.save(ui.screen,str(artifacts/f'{theme}-{page}.png'))
    ui.edit('city');ui.render()
    pygame.image.save(ui.screen,str(artifacts/'keyboard.png'))
    for rect,_ in ui.buttons:assert ui.screen.get_rect().contains(rect)
    ui.input='Cape Town';ui.submit();service.send.assert_called_with('search','Cape Town')
    ui.results=[dict(location.DEFAULT)]
    ui.render();pygame.image.save(ui.screen,str(artifacts/'search-results.png'))
    ui.editor='coordinates';ui.input='-33.88,18.7';ui.submit()
    assert ui.settings['location_mode']=='manual'
    assert ui.settings['manual_location']['latitude']==-33.88
    ui.detail('Wind');ui.render();pygame.image.save(ui.screen,str(artifacts/'metric-detail.png'));ui.modal=None
    ui.data['current']={'temperature_2m':21}
    ui.data['daily']=[];ui.data['hourly']=[];ui.editor=None
    for page in range(3):ui.nav.page=page;ui.render()
    pygame.quit()


def test_cached_display(tmp_path):
    from src.display import Display
    import pygame
    store=Store(tmp_path);store.write('forecast',weather.demo())
    service=Mock();service.results=queue.Queue()
    service.indoor.snapshot.return_value=dict(status='Unavailable', estimate=None)
    ui=Display(dict(settings.DEFAULTS,fullscreen=False),store,service)
    assert ui.data is not None and not ui.online
    ui.render();pygame.quit()


def test_malformed_saved_data(tmp_path):
    store=Store(tmp_path);store.write('location',{'latitude':'bad'})
    client=Mock();client.get.side_effect=requests.ConnectionError()
    assert location.resolve(settings.DEFAULTS,store,client)==location.DEFAULT
    assert weather.cached({'current':[]}) is None
    assert weather.cached(weather.demo()) is not None
    path=tmp_path/'config.json';path.write_text('[]')
    assert settings.load(path,store)['refresh_minutes']==15


def test_navigation_swipes_and_taps():
    import pygame
    from src.navigation import Navigation
    nav=Navigation()
    nav.event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=(600,200)))
    assert nav.event(pygame.event.Event(pygame.MOUSEBUTTONUP,button=1,pos=(300,210))) is None
    assert nav.page==1
    nav.event(pygame.event.Event(pygame.MOUSEBUTTONDOWN,button=1,pos=(20,450)))
    assert nav.event(pygame.event.Event(pygame.MOUSEBUTTONUP,button=1,pos=(21,450)))==(21,450)


def test_background_fetch_retains_cache_on_failure(tmp_path,monkeypatch):
    import time
    from src.service import Service
    store=Store(tmp_path);original=weather.demo();store.write('forecast',original)
    monkeypatch.setattr(location,'resolve',lambda *args:dict(location.DEFAULT))
    monkeypatch.setattr(weather,'fetch',Mock(side_effect=requests.ConnectionError()))
    service=Service(dict(settings.DEFAULTS),store)
    try:
        deadline=time.monotonic()+3
        kinds=[]
        while time.monotonic()<deadline:
            try:
                kind,_=service.results.get(timeout=.3);kinds.append(kind)
                if kind=='offline':break
            except queue.Empty:pass
        assert 'offline' in kinds
        assert store.read('forecast')==original
    finally:service.close()
