"""Fixed 800×480 touch UI. Icons are drawn locally, without image downloads."""
from datetime import datetime
import os
import sys
import queue
import time
import pygame
from . import weather, location
from .charts import temperature
from .navigation import Navigation
from .backlight import Backlight

W, H = 800, 480


class Display:
    def __init__(self, settings, store, service, demo=False):
        pygame.init()
        self.settings, self.store, self.service, self.demo = settings, store, service, demo
        self.fullscreen = settings['fullscreen'] if settings['fullscreen'] is not None else sys.platform.startswith('linux')
        self.screen = pygame.display.set_mode((W, H), pygame.FULLSCREEN if self.fullscreen else 0)
        pygame.display.set_caption('PiWeather • Smart Weather Station')
        try: pygame.display.set_allow_screensaver(False)
        except pygame.error: pass
        self.fonts = {size: pygame.font.Font(None, size) for size in (16, 18, 20, 22, 24, 28, 32, 38, 72, 92)}
        self.nav, self.buttons = Navigation(), []
        self.data = weather.demo() if demo else weather.cached(store.read('forecast'))
        self.online, self.message, self.modal = False, 'Connecting…', None
        self.editor, self.input, self.results = None, '', []
        self.hour_offset = 0
        self.calibration_page = False
        self.reset_pending = False
        self.actual_room = 22.0
        self.indoor_state = dict(status='Initialising', estimate=None)
        self.indoor_due = 0
        self.backlight = Backlight(settings.get('backlight_path'))
        self.bg, self.card, self.fg, self.muted, self.accent = (10, 20, 37), (21, 37, 59), (237, 245, 255), (155, 178, 203), (68, 205, 230)

    def text(self, text, x, y, size=24, color=None, width=None):
        font = self.fonts[size]
        text = str(text)
        if width:
            while font.size(text)[0] > width and text:
                text = text[:-2] + '…' if not text.endswith('…') else text[:-2] + '…'
        self.screen.blit(font.render(text, True, color or self.fg), (x, y))

    def button(self, rect, label, action, color=None):
        rect = pygame.Rect(rect)
        pygame.draw.rect(self.screen, color or self.card, rect, border_radius=9)
        self.text(label, rect.x+10, rect.y+(rect.height-22)//2, 22, width=rect.width-18)
        self.buttons.append((rect, action))

    def box(self, rect):
        pygame.draw.rect(self.screen, self.card, rect, border_radius=12)

    def value(self, value, kind='', digits=0):
        value = weather.convert(value, kind, self.settings['units'])
        return '—' if value is None else f'{value:.{digits}f}'

    def unit(self, kind):
        return {'temp': '°F', 'wind': 'mph', 'rain': 'in'}[kind] if self.settings['units'] == 'imperial' else {'temp': '°C', 'wind': 'km/h', 'rain': 'mm'}[kind]

    def icon(self, code, x, y, small=False):
        scale = .65 if small else 1
        def circle(c, px, py, r): pygame.draw.circle(self.screen, c, (int(x+px*scale), int(y+py*scale)), int(r*scale))
        if code is None:
            self.text('?', x, y, 28)
            return
        if code < 3:
            circle((255, 198, 69), 22, 21, 17)
        if code > 0:
            for a,b,r in [(22,32,17),(41,22,20),(60,34,15)]: circle((174, 198, 222),a,b,r)
            pygame.draw.rect(self.screen, (174,198,222), (int(x+20*scale),int(y+32*scale),int(42*scale),int(16*scale)))
        if code in (45,48):
            for dy in (53,60):pygame.draw.line(self.screen,(174,198,222),(int(x+12*scale),int(y+dy*scale)),(int(x+65*scale),int(y+dy*scale)),2)
        snow=code in (71,73,75,77,85,86)
        if snow:
            for dx in (26,48):
                px,py=int(x+dx*scale),int(y+56*scale)
                pygame.draw.line(self.screen,(220,245,255),(px-4,py),(px+4,py),2)
                pygame.draw.line(self.screen,(220,245,255),(px,py-4),(px,py+4),2)
        if code >= 51 and not snow:
            for dx in (25,43,61):
                pygame.draw.line(self.screen, (79,178,255), (int(x+dx*scale),int(y+53*scale)), (int(x+(dx-5)*scale),int(y+63*scale)), 3)
        if code >= 95:
            pygame.draw.lines(self.screen,(255,208,60),False,[(int(x+a*scale),int(y+b*scale)) for a,b in [(36,40),(27,57),(42,53),(32,63)]],3)

    def hours(self):
        if not self.data: return []
        now = weather.local_now(self.data['timezone'])
        result = []
        for row in self.data['hourly']:
            try:
                stamp = datetime.fromisoformat(row['time'])
                if stamp.tzinfo is None: stamp = stamp.replace(tzinfo=weather.zone(self.data['timezone']))
                if stamp >= now.replace(minute=0, second=0, microsecond=0): result.append(row)
            except (ValueError, KeyError): pass
        return result[:24]

    def dashboard(self):
        d = self.data
        c, daily = d['current'], d['daily']
        self.box((18, 86, 444, 190))
        self.text(self.value(c.get('temperature_2m'), 'temp')+'\u00b0', 34, 96, 72)
        self.icon(c.get('weather_code'), 218, 103)
        today = next((r for r in daily if r.get('time') == weather.local_now(d['timezone']).date().isoformat()), {})
        self.text('Min '+self.value(today.get('temperature_2m_min'),'temp')+'\u00b0  Max '+self.value(today.get('temperature_2m_max'),'temp')+'\u00b0',34,164,22,self.muted)
        self.text(weather.condition(c.get('weather_code')),34,195,28,width=280)
        self.text('Feels like '+self.value(c.get('apparent_temperature'),'temp')+self.unit('temp'),34,239,20,self.muted)
        self.text('Indoor',326,103,22,self.muted)
        self.text('Temperature',326,125,20,self.muted)
        indoor = self.indoor_state
        label = f"{indoor['estimate']:.1f}\u00b0C" if indoor['estimate'] is not None else indoor['status']
        self.text(label,326,156,28 if indoor['estimate'] is not None else 20,width=125)
        self.text('Estimated',326,191,18,self.muted)
        hours = self.hours()
        uv = hours[0].get('uv_index') if hours else None
        metrics = [('Wind',self.value(c.get('wind_speed_10m'),'wind')+' '+self.unit('wind')+' '+weather.compass(c.get('wind_direction_10m'))),
                   ('Humidity',self.value(c.get('relative_humidity_2m'))+'%'),
                   ('Rain today',self.value(daily[0].get('precipitation_sum') if daily else None,'rain',1)+' '+self.unit('rain')),
                   ('UV index',self.value(uv, digits=1))]
        for i,(name,value) in enumerate(metrics):
            x,y=478+(i%2)*152,86+(i//2)*98
            self.button((x,y,144,90),'',lambda n=name:self.detail(n))
            self.text(name,x+10,y+12,20,self.muted)
            self.text(value,x+10,y+43,22,width=128)
        for i,row in enumerate(daily[1:5]):
            x=18+i*195
            self.box((x,288,184,112))
            self.text(datetime.fromisoformat(row['time']).strftime('%a'),x+12,298,24)
            self.icon(row.get('weather_code'),x+106,297,True)
            self.text(self.value(row.get('temperature_2m_max'),'temp')+'° / '+self.value(row.get('temperature_2m_min'),'temp')+'°',x+12,332,28)
            self.text('Rain '+self.value(row.get('precipitation_probability_max'))+'%',x+12,371,20,self.muted)

    def detail(self, name):
        c=self.data['current']; daily=self.data['daily']
        info = {
            'Wind': [f"Speed: {self.value(c.get('wind_speed_10m'),'wind')} {self.unit('wind')}",f"Gusts: {self.value(c.get('wind_gusts_10m'),'wind')} {self.unit('wind')}",f"Direction: {weather.compass(c.get('wind_direction_10m'))} ({self.value(c.get('wind_direction_10m'))}°)"],
            'Humidity': [f"Relative humidity: {self.value(c.get('relative_humidity_2m'))}%", f"Sea-level pressure: {self.value(c.get('pressure_msl'))} hPa"],
            'Rain today': [f"Today: {self.value(daily[0].get('precipitation_sum') if daily else None,'rain',1)} {self.unit('rain')}", f"Current precipitation: {self.value(c.get('precipitation'),'rain',1)} {self.unit('rain')}"],
            'UV index': ['0–2 Low  |  3–5 Moderate  |  6–7 High', '8–10 Very high  |  11+ Extreme']}
        if daily:
            def clock(key):
                try:return datetime.fromisoformat(daily[0][key]).strftime('%H:%M')
                except (KeyError,ValueError,TypeError):return '—'
            info[name] += ['Sunrise '+clock('sunrise')+'   Sunset '+clock('sunset')]
        self.modal=(name,info[name])

    def hourly(self):
        hours=self.hours()
        self.text('Next 24 hours · temperature',22,88,28)
        temperature(self.screen,pygame.Rect(35,128,725,90),[weather.convert(r.get('temperature_2m'),'temp',self.settings['units']) for r in hours],self.accent)
        for i in (0,6,12,18,23):
            if i<len(hours): self.text(hours[i]['time'][11:16],30+int(i*725/23),222,18,self.muted)
        for label,x in [('Time',26),('Temp '+self.unit('temp'),145),('Rain',252),('Chance',385),('Wind / gusts',509)]:
            self.text(label,x,253,22,self.muted)
        valid=[weather.convert(r.get('temperature_2m'),'temp',self.settings['units']) for r in hours if r.get('temperature_2m') is not None]
        if valid:
            self.text(f'{max(valid):.0f}°',25,114,16,self.muted)
            self.text(f'{min(valid):.0f}°',25,201,16,self.muted)
        for i,row in enumerate(hours[self.hour_offset:self.hour_offset+3]):
            y=282+i*34
            self.text(row['time'][11:16],26,y,24)
            self.text(self.value(row.get('temperature_2m'),'temp')+'°',145,y,24)
            self.text(self.value(row.get('precipitation'),'rain',1)+' '+self.unit('rain'),252,y,24)
            self.text(self.value(row.get('precipitation_probability'))+'%',385,y,24)
            self.text(self.value(row.get('wind_speed_10m'),'wind')+' / '+self.value(row.get('wind_gusts_10m'),'wind')+' '+self.unit('wind'),509,y,24)
        self.button((612,365,76,40),'Prev',lambda:self.shift_hours(-3))
        self.button((696,365,82,40),'Next',lambda:self.shift_hours(3))
        self.text(f'{self.hour_offset+1}–{min(self.hour_offset+3,len(hours))} of {len(hours)}',25,382,18,self.muted)

    def shift_hours(self, amount): self.hour_offset=max(0,min(max(0,len(self.hours())-3),self.hour_offset+amount))

    def seven(self):
        for label,x in [('Day',28),('Conditions',176),('High / low',360),('Rain',504),('Chance',601),('Wind',709)]:
            self.text(label,x,86,20,self.muted)
        for i,row in enumerate(self.data['daily'][:7]):
            y=116+i*40
            if i%2==0:self.box((18,y-3,764,37))
            self.text(datetime.fromisoformat(row['time']).strftime('%a %d'),28,y,22)
            self.icon(row.get('weather_code'),116,y-9,True)
            self.text(weather.condition(row.get('weather_code')),176,y,18,width=177)
            self.text(self.value(row.get('temperature_2m_max'),'temp')+'° / '+self.value(row.get('temperature_2m_min'),'temp')+'°',360,y,22)
            self.text(self.value(row.get('precipitation_sum'),'rain',1),504,y,22)
            self.text(self.value(row.get('precipitation_probability_max'))+'%',601,y,22)
            self.text(self.value(row.get('wind_speed_10m_max'),'wind'),709,y,22)
        self.text('Rain in '+self.unit('rain')+' · wind in '+self.unit('wind'),24,402,16,self.muted)

    def save(self):
        self.store.write('settings',self.settings)
        self.service.send('settings',dict(self.settings))

    def cycle(self,key,values):
        current=self.settings[key]
        self.settings[key]=values[(values.index(current)+1)%len(values)] if current in values else values[0]
        self.save()

    def settings_page(self):
        if self.calibration_page:
            self.indoor_calibration(); return
        s=self.settings
        self.button((20,88,240,48),'Location: '+s['location_mode'],lambda:self.cycle('location_mode',['automatic','manual']) if s.get('manual_location') else self.set_auto())
        self.button((278,88,242,48),'Detect location now',self.detect)
        self.button((538,88,242,48),'Search city',lambda:self.edit('city'))
        self.button((20,148,370,48),'Enter latitude, longitude',lambda:self.edit('coordinates'))
        self.button((408,148,372,48),'Refresh: '+str(int(s['refresh_minutes']))+' min',lambda:self.cycle('refresh_minutes',[5,15,30,60,120]))
        self.button((20,208,370,48),'Units: '+s['units'],lambda:self.cycle('units',['metric','imperial']))
        self.button((408,208,372,48),'Theme: '+s['theme'],lambda:self.cycle('theme',['day','night','auto']))
        self.button((20,268,370,48),'Fullscreen: '+str(self.fullscreen),self.toggle_fullscreen)
        self.button((408,268,372,48),'Night dim: '+str(round(s['night_dim']*100))+'%',lambda:self.cycle('night_dim',[0,.25,.5,.75]))
        self.button((20,328,370,48),'Refresh weather now',lambda:self.service.send('refresh'))
        self.button((408,328,372,48),'Restart application',lambda:setattr(self,'restart',True))
        self.button((20,382,760,40),'Indoor Temperature Calibration',lambda:setattr(self,'calibration_page',True))

    def update_indoor(self):
        self.indoor_state = self.service.indoor.snapshot()
        self.indoor_due = time.monotonic()+30

    def calibrate_indoor(self):
        try:
            self.message = self.service.indoor.calibrate(self.actual_room)
            self.update_indoor()
        except (ValueError, OSError) as error:
            self.message = str(error)

    def reset_indoor(self):
        if not self.reset_pending:
            self.reset_pending = True
            return
        try:
            self.service.indoor.reset()
            self.update_indoor()
            self.message = 'Calibration reset'
            self.reset_pending = False
        except OSError:
            self.message = 'Could not save calibration reset'

    def indoor_calibration(self):
        state = self.indoor_state
        self.text('Indoor Temperature Calibration',22,86,28)
        def number(key, suffix='', digits=1):
            value = state.get(key)
            return 'Unavailable' if value is None else f'{value:.{digits}f}'+suffix
        lines = [('CPU temperature',number('cpu','\u00b0C')), ('Average CPU utilisation',number('usage','%')),
                 ('Estimated room temperature',number('estimate','\u00b0C') if state.get('estimate') is not None else state['status']),
                 ('Fan / CPU frequency',number('fan',' RPM',0)+' / '+number('frequency',' MHz',0)),
                 ('Calibration adjustment',number('adjustment','\u00b0C'))]
        for i,(label,value) in enumerate(lines):
            self.text(label,22,125+i*29,22,self.muted)
            self.text(value,300,125+i*29,22,width=475)
        stamp = state.get('last_calibration')
        try: stamp = datetime.fromisoformat(stamp).astimezone().strftime('%d %b %Y %H:%M') if stamp else 'Never'
        except (TypeError,ValueError): stamp = 'Unknown'
        self.text('Last calibration: '+stamp,22,272,18,self.muted)
        self.text('Actual Room Temperature (\u00b0C)',22,304,22)
        self.button((350,295,65,46),'-',lambda:self.adjust_actual(-.1))
        self.text(f'{self.actual_room:.1f}',436,308,28)
        self.button((535,295,65,46),'+',lambda:self.adjust_actual(.1))
        self.text('Calibrate after 15 minutes under stable conditions.',22,348,18,self.muted)
        self.text(self.message,22,369,18,self.accent,width=755)
        self.button((20,392,170,44),'Back',self.close_calibration)
        self.button((205,392,300,44),'Confirm reset' if self.reset_pending else 'Reset Calibration',self.reset_indoor)
        self.button((520,392,260,44),'Calibrate',self.calibrate_indoor)

    def adjust_actual(self, amount):
        self.actual_room = round(max(-20,min(60,self.actual_room+amount)),1)

    def close_calibration(self):
        self.calibration_page = self.reset_pending = False

    def set_auto(self):
        self.settings['location_mode']='automatic'; self.save()

    def detect(self):
        self.set_auto(); self.service.send('detect'); self.message='Detecting location…'

    def toggle_fullscreen(self):
        self.fullscreen=not self.fullscreen
        self.screen=pygame.display.set_mode((W,H),pygame.FULLSCREEN if self.fullscreen else 0)
        self.settings['fullscreen']=self.fullscreen; self.save()

    def edit(self,kind):
        self.editor,self.input,self.results=kind,'',[]

    def use_location(self, row):
        self.settings['manual_location']=row;self.settings['location_mode']='manual';self.save()
        self.editor=None;self.message='Updating selected location…'

    def submit(self):
        if self.editor=='city':
            if len(self.input.strip())>=2:
                self.service.send('search',self.input.strip());self.message='Searching…'
            else:self.message='Enter at least two letters'
        else:
            try:
                lat,lon=self.input.split(',')
                self.use_location(location.validate(dict(latitude=lat.strip(),longitude=lon.strip(),city='Manual coordinates')))
            except (ValueError,KeyError):self.message='Use latitude, longitude (e.g. -33.88,18.70)'

    def keyboard(self):
        self.screen.fill(self.bg);self.buttons=[]
        self.text('Search city' if self.editor=='city' else 'Latitude, longitude',20,16,32)
        self.button((670,10,110,44),'Close',lambda:setattr(self,'editor',None))
        self.box((20,63,760,44));self.text(self.input or 'Type here…',30,74,24,width=730)
        if self.results:
            for i,row in enumerate(self.results[:5]):
                self.button((20,115+i*46,760,42),f"{row['city']}, {row['region']}, {row['country']}",lambda r=row:self.use_location(r))
            self.button((20,365,220,44),'Edit search',lambda:setattr(self,'results',[]))
        else:
            for j,letters in enumerate(['1234567890','QWERTYUIOP','ASDFGHJKL','ZXCVBNM.,-']):
                for i,ch in enumerate(letters):
                    self.button((20+i*76,119+j*52,70,46),ch,lambda c=ch:self.add(c))
            self.button((20,332,280,46),'Space',lambda:self.add(' '))
            self.button((310,332,150,46),'Backspace',self.backspace)
            self.button((470,332,310,46),'Search' if self.editor=='city' else 'Save coordinates',self.submit)
        self.text(self.message,20,424,20,self.muted,width=750)

    def add(self,char): self.input=(self.input+char)[:100]
    def backspace(self): self.input=self.input[:-1]

    def render(self):
        if time.monotonic() >= self.indoor_due:
            self.update_indoor()
        is_night=self.settings['theme']=='night' or (self.settings['theme']=='auto' and self.data and not self.data['current'].get('is_day',1))
        day=self.settings['theme']=='day' or (self.settings['theme']=='auto' and self.data and self.data['current'].get('is_day',1))
        self.bg,self.card,self.fg,self.muted=((225,235,245),(247,250,255),(19,37,58),(63,86,111)) if day else ((10,20,37),(21,37,59),(237,245,255),(155,178,203))
        self.screen.fill(self.bg);self.buttons=[]
        if self.editor:self.keyboard();return
        d=self.data
        name=d['location']['city'] if d else 'Smart Weather Station'
        self.text(name,20,12,32,width=490)
        source=d['location'].get('source','approximate') if d else 'Starting up'
        self.text(('DEMO · ' if self.demo else '')+source.upper(),22,50,18,self.accent)
        now=weather.local_now(d['timezone'] if d else 'UTC')
        self.text(now.strftime('%H:%M'),650,10,38)
        self.text(now.strftime('%a, %d %b %Y'),575,51,20,self.muted)
        if self.nav.page==3:self.settings_page()
        elif not d:
            self.text('Loading weather…',220,175,38)
            self.text('Cached weather will appear here when available.',160,235,24,self.muted)
        elif self.nav.page==0:self.dashboard()
        elif self.nav.page==1:self.hourly()
        else:self.seven()
        status='Demo' if self.demo else 'Internet OK' if self.online else 'Offline / service unavailable'
        updated=''
        if d:
            try: updated=datetime.fromisoformat(d['fetched_at']).astimezone(weather.zone(d['timezone'])).strftime('%d %b %H:%M')
            except (ValueError,KeyError): updated='unknown'
        stale=d and weather.outdated(d,self.settings['refresh_minutes'])
        if not (self.nav.page == 3 and self.calibration_page):
            self.text(status+' · Updated '+updated+(' · OUTDATED' if stale else ''),20,418,16,self.muted,width=760)
        for i,label in enumerate(['Dashboard','Hourly','7 days','Settings']):
            self.button((8+i*198,440,190,40),label,lambda p=i:setattr(self.nav,'page',p), (36,86,111) if self.nav.page==i else None)
        if self.modal:
            self.buttons=[]
            backdrop=pygame.Surface((W,H),pygame.SRCALPHA)
            backdrop.fill((0,0,0,150));self.screen.blit(backdrop,(0,0))
            self.box((80,90,640,320));self.text(self.modal[0],105,108,32)
            for i,line in enumerate(self.modal[1]):self.text(line,105,158+i*42,24,width=585)
            self.button((535,349,150,46),'Close',lambda:setattr(self,'modal',None))
        self.backlight.set(self.settings['night_dim'] if is_night else 0)
        if is_night and self.settings['night_dim'] and self.backlight.path is None:
            shade=pygame.Surface((W,H),pygame.SRCALPHA);shade.fill((0,0,0,int(255*self.settings['night_dim'])));self.screen.blit(shade,(0,0))

    def run(self, smoke=None):
        self.restart=False
        clock=pygame.time.Clock();running=True;frames=0
        while running and not self.restart:
            while True:
                try:kind,value=self.service.results.get_nowait()
                except queue.Empty:break
                if kind=='weather':self.data=value;self.message='Weather updated'
                elif kind=='online':self.online=True
                elif kind=='offline':self.online=False;self.message=value
                elif kind=='search':self.results=value;self.message='Select a city' if value else 'No matching cities'
                elif kind=='error':self.message=value
            for event in pygame.event.get():
                if event.type==pygame.QUIT:running=False
                elif event.type==pygame.KEYDOWN:
                    if self.editor:
                        if event.key==pygame.K_BACKSPACE:self.backspace()
                        elif event.key==pygame.K_RETURN:self.submit()
                        elif event.key==pygame.K_ESCAPE:self.editor=None
                        elif event.unicode and event.unicode.isprintable():self.add(event.unicode)
                    elif event.key==pygame.K_ESCAPE:running=False
                    elif event.key in (pygame.K_LEFT,pygame.K_RIGHT):self.nav.page=(self.nav.page+(1 if event.key==pygame.K_RIGHT else -1))%4
                else:
                    if event.type in (pygame.MOUSEBUTTONDOWN,pygame.MOUSEBUTTONUP) and getattr(event,'touch',False):
                        continue
                    if event.type in (pygame.FINGERDOWN,pygame.FINGERUP):
                        event=pygame.event.Event(pygame.MOUSEBUTTONDOWN if event.type==pygame.FINGERDOWN else pygame.MOUSEBUTTONUP,
                                                 button=1,pos=(min(W-1,int(event.x*W)),min(H-1,int(event.y*H))))
                    point=self.nav.event(event)
                    if point:
                        for rect,action in reversed(self.buttons):
                            if rect.collidepoint(point):action();break
            self.render();pygame.display.flip();clock.tick(self.settings['fps']);frames+=1
            if smoke and frames>=smoke:running=False
        self.backlight.restore()
        pygame.quit()
        return self.restart
