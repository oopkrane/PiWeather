# PiWeather — Smart Weather Station

An 800 × 480 Pygame weather station for Raspberry Pi Zero 2 W/WH, Pi 4/5 and Windows. Four screens provide current conditions, a 24-hour temperature graph and paged hourly details, a seven-day forecast, and touch settings. All graphics and fonts are local. Demo mode works without a network connection.

## Windows development

Install Python 3.11 or newer with the Python launcher. In PowerShell:

```powershell
cd C:\LATRO\Software\PiWeather
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --demo
# Live mode:
.\.venv\Scripts\python.exe main.py
```

Open this folder in VS Code and choose `.venv\Scripts\python.exe` as the interpreter. Windows defaults to a window. Escape closes the application; the arrow keys change screens. The installer-free commands work without PowerShell script activation.

## Raspberry Pi installation

Use Raspberry Pi OS **with Desktop**, a reliable power supply and a good microSD card. The graphical session is required; this is not a console framebuffer application. A 32-bit OS can reduce memory consumption on the 512 MB Zero 2 W; 64-bit Raspberry Pi OS is also supported when Python/SDL dependencies are available. Python 3.11+ is required.

Copy or clone this project to a directory owned by your desktop user, then run as that user:

```bash
cd /path/to/PiWeather
bash scripts/install-pi.sh
.venv/bin/python main.py --demo
.venv/bin/python main.py
bash scripts/setup-autostart.sh
```

The installer uses `sudo` only for OS dependencies and automatically creates a virtual environment and installs Python dependencies. On an ARM release without a pygame-ce wheel, pip builds it from source using the SDL development dependencies; this can take substantial time on a Zero.

Enable **desktop auto-login** using `sudo raspi-config` so the display session starts after a power interruption. Run the app without sudo. Linux defaults to fullscreen. `--windowed` overrides this for a development session.

Autostart detects an active labwc or Wayfire compositor, otherwise uses an XDG desktop entry for LXDE/X11. For SSH installation or a different default desktop, select explicitly:

```bash
bash scripts/setup-autostart.sh labwc
# Alternatives: wayfire or xdg
```

The launcher inherits the real graphical session environment and restarts an unexpected process failure after ten seconds. A normal Escape/window close exits until the next desktop login. Changing desktop environments requires removing the previous PiWeather autostart entry before configuring the new one, to avoid two running instances. Entries are in `~/.config/labwc/autostart`, `~/.config/wayfire.ini` (`autostart.piweather`) or `~/.config/autostart/piweather.desktop`. Wayfire configuration is backed up before editing. Do not run the setup script as root.

## Waveshare 5-inch HDMI touchscreen

1. Confirm the exact model/revision on the display PCB and use that model's Waveshare wiring guide. HDMI carries video; USB commonly carries touch and may also provide power. Some resistive models use a GPIO/SPI touch controller and need their model-specific overlay. A generic HDMI display configuration cannot determine the touch controller.
2. Connect HDMI (mini HDMI on the Zero) and the appropriate touch connection. Power according to the manufacturer's guide; avoid undervoltage.
3. In Raspberry Pi OS Screen Configuration, choose landscape **800 × 480** at 100% scaling. Check the desktop fits before starting PiWeather. If EDID does not advertise the mode, follow the board's current KMS instructions; a kernel mode such as `video=HDMI-A-1:800x480@60D` may be needed on the existing single line in `/boot/firmware/cmdline.txt`. Verify the connector name and supported timing first. Do not copy legacy `hdmi_*` recipes blindly onto a KMS installation.
4. Verify taps align with the desktop pointer. Apply controller-specific calibration outside the application. On X11, inspect with `xinput`; on Wayland, use the compositor's libinput configuration. Rotation must be applied to both video and touch.
5. Test all four corners, keyboard input and horizontal swipes. Controls use a single pointer and require no multitouch.

Display setup reference: [Raspberry Pi configuration documentation](https://www.raspberrypi.com/documentation/computers/configuration.html). Physical wiring and calibration cannot be verified from a Windows host.

## Location and weather

Automatic mode calls [GeoJS](https://get.geojs.io/v1/ip/geo.json) on startup. Only coordinates, city, region, country, timezone and source are retained; the response's IP field is discarded. IP geolocation is approximate and may describe the ISP/VPN exit location. Failed lookup uses the saved position, then Brackenfell (-33.884, 18.699). Requests have finite timeouts and the worker retries failed weather requests at 5, 10, 20…300 seconds. There is no blocking network call in the render loop. Startup can show cached weather immediately while the network becomes available.

Settings offers automatic/manual location, immediate detection, city search, coordinate entry, refresh intervals, metric/imperial units, day/night/automatic themes, dimming, fullscreen and restart. Search results include region and country. The touch keyboard also accepts a physical keyboard. Manual coordinates initially use UTC until the forecast service supplies their timezone. Detect Location switches back to automatic mode. GPS is reserved in the configuration for a future USB receiver adapter and currently uses the saved/default fallback; no GPS fix is claimed or fabricated.

Weather uses [Open-Meteo forecast documentation](https://open-meteo.com/en/docs) and [geocoding documentation](https://open-meteo.com/en/docs/geocoding-api), with `timezone=auto`, seven days, hourly and current fields. Temperatures are stored in Celsius, wind in km/h and rain in mm; imperial conversion happens at display time. Precipitation probability and UV come from hourly/daily forecasts rather than unavailable current fields. Tap dashboard metrics for pressure, gusts, direction and sunrise/sunset details. Daily rainfall is the forecast daily total, not a local rain-gauge measurement.

The dashboard shows the last successful retrieval and marks it OUTDATED after the configured refresh interval. An offline/service status means the last network request failed; it does not distinguish a Wi-Fi outage from a remote API outage. Forecasts remain labeled with their own location until a new location's forecast succeeds. Demo mode never writes sample weather over the live forecast cache.

Open-Meteo's free endpoint has usage and commercial-use conditions. Check the provider's current terms for a commercial deployment. Forecast data attribution: Open-Meteo and its underlying weather models.

## Configuration, storage and continuous use

`config.json` supplies defaults. Settings changed in the UI persist to `data/settings.json` and override those defaults on restart. Remove that saved file to restore config defaults. `fullscreen: null` selects the platform default. Refresh defaults to 15 minutes (UI range 5–120); FPS defaults to 15 (validated range 5–30). The application uses a single bounded network queue, one worker thread, small JSON forecasts, bundled fonts and locally drawn icons. No browser engine or large image assets are needed.

`data/location.json` and `data/forecast.json` are atomic last-success caches. Writes flush before atomic replacement; corrupt JSON is ignored. Keep this directory writable. Logs rotate at 500 KB with two backups in `data/weather.log`, and also go to stderr. Override storage with `--data-dir /path` or `PIWEATHER_DATA_DIR`. No credentials or API keys are required.

The default theme is dark navy (Night). Automatic theme follows the selected location's current `is_day` forecast flag. Day mode uses a light high-contrast palette; night uses navy. Night dimming defaults to 25%. The default is a visual overlay, which reduces visible brightness but does not reduce an HDMI backlight's electrical power. If your Linux display exposes a writable sysfs backlight directory, set `backlight_path`, for example to the appropriate device under `/sys/class/backlight`. Hardware brightness is restored on normal shutdown. Configure narrowly scoped device permissions outside this app; do not run the app as root. Most HDMI Waveshare boards do not expose a Pi-controllable backlight and may require their own physical brightness control.

SDL screensaver inhibition is requested for the lifetime of the window. The Pi launcher also disables X11 screen blanking/DPMS when `xset` is available. For Wayland installations with an independent idle daemon, disable screen blanking in Raspberry Pi OS preferences or its compositor settings. Do not assume an SDL inhibition request overrides an explicitly configured system idle policy.

## SSH deployment

Enable SSH and configure Wi-Fi using Raspberry Pi Imager or Raspberry Pi OS settings. Replace placeholders with your actual account and hostname:

```powershell
scp -r main.py config.json requirements.txt README.md src assets scripts user@hostname:~/PiWeather/
ssh user@hostname
```

Create `~/PiWeather` on the Pi first. In the SSH session run `bash ~/PiWeather/scripts/install-pi.sh` and `bash ~/PiWeather/scripts/setup-autostart.sh labwc` (or the installed environment). Reboot after enabling desktop auto-login. Do not copy the Windows `.venv`; install dependencies on the Pi. SSH alone does not supply a graphical display; launch from the desktop or let its autostart run the app.

## Tests and verification

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe main.py --demo --windowed --smoke 30
```

Tests cover detection, saved/manual fallback, coordinate validation, IP minimization, response parsing, missing fields, caching, conversions, timezones, API parameters, search and all four screens at 800 × 480 in each theme. UI tests use SDL's dummy driver and save screen PNGs into pytest's temporary directory; `--basetemp artifacts/test-run` provides a predictable local output location after creating `artifacts`. Hardware verification still requires a Pi: verify cold boot, Wi-Fi loss/recovery, abrupt power restoration, real touch alignment, screen blanking and at least a 24-hour soak with memory/CPU monitoring. Desktop tests cannot establish those hardware acceptance criteria.

## Troubleshooting

* **No weather:** check DNS, system date/time, Wi-Fi and HTTPS access to GeoJS/Open-Meteo. Read `data/weather.log`. Cached data is retained through failures.
* **Wrong city:** IP locations are approximate. Search and select a city in Settings, or enter coordinates.
* **No display / unsupported resolution:** check desktop Screen Configuration and HDMI timing before launching; use `--windowed` for diagnosis.
* **No touch:** confirm the correct USB/GPIO controller wiring and OS input device; calibrate in the graphical environment.
* **Autostart missing:** verify desktop auto-login and the correct labwc/Wayfire/XDG entry. Launch `bash scripts/run-pi.sh` in a desktop terminal to see errors.
* **Night mode too dark:** select Day or decrease Night dim in Settings. Hardware permission errors fall back to the visual overlay.
* **Slow ARM dependency build:** use a supported Python/OS combination with wheels or allow the source build to finish; verify free disk space and swap. Monitor sustained memory on the actual Zero before deployment.

## Project map

`main.py` handles launch/logging; `src/location.py` geolocation/search; `src/weather.py` forecast parsing/conversions/demo; `src/cache.py` persistence; `src/settings.py` configuration; `src/service.py` network scheduling; `src/display.py` screens/keyboard; `src/charts.py` plotting; `src/navigation.py` gestures; `src/backlight.py` optional hardware brightness. `scripts/` contains Pi installation and startup setup. `assets/` documents the bundled font and procedural icon choices.

### Estimated indoor temperature

The main dashboard card shows today's minimum/maximum (in the selected weather
units) and Indoor Temperature (always Celsius, one decimal, marked Estimated).
The indoor reading refreshes every 30 seconds. A separate lightweight worker
samples the Pi CPU thermal sensor, CPU usage, clock and available fan RPM every
10 seconds, averaging up to five minutes. It needs at least one minute of data;
missing Pi sensors show Unavailable, including on desktop computers.

Open Settings > Indoor Temperature Calibration. Use the large +/- controls to
enter a thermometer reading, then Calibrate. Let the installed Pi stabilise for
at least 15 minutes first. Calibration compares smoothed 30-second averages across the five-minute window.
Brief CPU spikes are tolerated; temperature swings above 3 C or load swings above
20 percentage points prevent calibration, with the measured swings shown.
Reset Calibration requires a second tap to confirm. Calibration updates the
reading immediately and survives restarts in the data directory's indoor.json.
That file also contains configurable base_offset (17.0), load_coefficient (0.22)
and calibration_adjustment (0.0), plus up to 100 calibration readings. Stop the
application before manually editing coefficients. With at least five stable
readings spanning 20 percentage points of load, a bounded linear fit can update
the coefficients; poor fits retain the previous model. No CPU load is generated.

This is an enclosure-dependent estimate, not a replacement for an ambient sensor.
Recalibrate after changing the enclosure, cooling or ventilation. Update installed
dependencies with `.venv/bin/python -m pip install -r requirements.txt` on the Pi.
