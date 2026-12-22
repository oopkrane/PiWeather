import argparse
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser(description='800×480 Raspberry Pi weather station')
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--windowed',action='store_true')
    parser.add_argument('--data-dir',type=Path,default=Path(os.environ.get('PIWEATHER_DATA_DIR',Path(__file__).resolve().parent/'data')))
    parser.add_argument('--smoke',type=int,help='Exit after this many frames')
    args=parser.parse_args()
    from src.cache import Store
    from src.settings import load
    from src.service import Service
    from src.display import Display
    store=Store(args.data_dir)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',handlers=[RotatingFileHandler(store.root/'weather.log',maxBytes=500_000,backupCount=2),logging.StreamHandler()])
    settings=load(Path(__file__).parent/'config.json',store)
    logging.info('Starting PiWeather; demo=%s, location_mode=%s',args.demo,settings['location_mode'])
    if args.windowed:settings['fullscreen']=False
    service=Service(settings,store,args.demo)
    display=None
    try:
        display=Display(settings,store,service,args.demo)
        restart=display.run(args.smoke)
    finally:
        if display:display.backlight.restore()
        service.close()
    if restart:os.execv(sys.executable,[sys.executable,*sys.argv])


if __name__=='__main__':main()
