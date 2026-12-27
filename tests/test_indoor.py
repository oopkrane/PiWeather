import pytest
from src.cache import Store
from src.indoor import IndoorTemperature


def monitor(tmp_path, cpu=44.2, usage=12):
    return IndoorTemperature(Store(tmp_path), reader=lambda:dict(cpu=cpu,usage=usage,frequency=1500,fan=None), start=False)


def ready(m, start=0):
    for t in range(start,start+61,10):
        m.sample(t)


def test_estimate_calibration_and_persistence(tmp_path):
    m=monitor(tmp_path)
    m.sample(0)
    assert m.snapshot()['status']=='Initialising'
    ready(m)
    assert m.snapshot()['estimate']==pytest.approx(24.56)
    m.calibrate(22.5)
    assert m.snapshot()['estimate']==pytest.approx(22.5)
    restored=monitor(tmp_path);ready(restored)
    assert restored.snapshot()['estimate']==pytest.approx(22.5)
    assert restored.model['readings'][0]['actual']==22.5
    restored.reset()
    assert monitor(tmp_path).model['calibration_adjustment']==0


def test_missing_sensor_and_recovery(tmp_path):
    m=monitor(tmp_path);ready(m)
    def missing():raise OSError('missing')
    m.reader=missing;m.sample(70)
    assert m.snapshot()['status']=='Unavailable'
    assert m.snapshot()['estimate'] is None
    with pytest.raises(ValueError):m.calibrate(22)
    m.reader=lambda:dict(cpu=44,usage=10,frequency=None,fan=None)
    m.sample(80)
    assert m.snapshot()['status']=='Initialising'


def test_unstable_and_invalid_calibration(tmp_path):
    m=monitor(tmp_path);ready(m)
    m.reader=lambda:dict(cpu=55,usage=80,frequency=None,fan=None)
    m.sample(70)
    with pytest.raises(ValueError,match='changing'):m.calibrate(22)
    with pytest.raises(ValueError):m.calibrate(float('nan'))
    assert not (tmp_path/'indoor.json').exists()


def test_rolling_window(tmp_path):
    m=monitor(tmp_path);ready(m)
    m.sample(500)
    assert len(m.samples)==1
    assert m.snapshot()['status']=='Initialising'


def test_regression_rejects_bad_fit_and_accepts_varied_readings(tmp_path):
    m=monitor(tmp_path)
    for usage in [0,10,20,30,40]:
        m.samples.clear()
        m.reader=lambda u=usage:dict(cpu=22+15+.15*u,usage=u,frequency=None,fan=None)
        ready(m)
        m.calibrate(22)
    assert m.model['base_offset']==pytest.approx(15)
    assert m.model['load_coefficient']==pytest.approx(.15)
    m.samples.clear()
    m.reader=lambda:dict(cpu=90,usage=50,frequency=None,fan=None)
    ready(m);m.calibrate(22)
    assert m.model['base_offset']==pytest.approx(15)


def test_calibration_screen_and_dashboard(tmp_path):
    import queue
    import pygame
    from unittest.mock import Mock
    from src.display import Display
    from src.settings import DEFAULTS
    m=monitor(tmp_path);ready(m)
    service=Mock();service.results=queue.Queue();service.indoor=m
    ui=Display(dict(DEFAULTS,fullscreen=False,night_dim=0),Store(tmp_path),service,True)
    ui.render()
    pygame.image.save(ui.screen,str(tmp_path/'dashboard.png'))
    ui.nav.page=3;ui.calibration_page=True;ui.render()
    assert all(ui.screen.get_rect().contains(rect) for rect,_ in ui.buttons)
    pygame.image.save(ui.screen,str(tmp_path/'calibration.png'))
    ui.actual_room=22.5;ui.calibrate_indoor()
    assert ui.indoor_state['estimate']==pytest.approx(22.5)
    ui.reset_indoor();assert ui.reset_pending
    assert m.model['calibration_adjustment']!=0
    ui.reset_indoor();assert m.model['calibration_adjustment']==0
    pygame.quit()


def test_brief_normal_spikes_allow_calibration(tmp_path):
    m=monitor(tmp_path)
    for t in range(0,301,10):
        cpu, usage = (46.5,32) if t==150 else (44,10)
        m.reader=lambda c=cpu,u=usage:dict(cpu=c,usage=u,frequency=None,fan=None)
        m.sample(t)
    assert m.snapshot()['stable']
    m.calibrate(22)
    assert m.snapshot()['estimate']==pytest.approx(22)


def test_sustained_warming_blocks_until_window_recovers(tmp_path):
    m=monitor(tmp_path)
    for t in range(0,301,10):
        m.reader=lambda c=40+t/50:dict(cpu=c,usage=10,frequency=None,fan=None)
        m.sample(t)
    with pytest.raises(ValueError,match='CPU swing'):
        m.calibrate(22)
    m.reader=lambda:dict(cpu=46,usage=10,frequency=None,fan=None)
    for t in range(310,611,10):m.sample(t)
    m.calibrate(22)
    assert m.snapshot()['estimate']==pytest.approx(22)
