import time

from . import service

if __name__ == "__main__":
    service.init()
    while True:
        try:
            service.drain()
        except Exception as err:
            print("Worker error", type(err).__name__, flush=True)
        time.sleep(1)
