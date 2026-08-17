import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from common.config_loader import load_config
from city.base_city import run_city_case
import carla

def run(stop_event=None):
    client = carla.Client('127.0.0.1', 2000)
    client.set_timeout(30.0)
    config_file = os.path.join(os.path.dirname(__file__), "config", "case_3.yaml")
    config = load_config(config_file)
    try:
        run_city_case(client=client, config=config, stop_event=stop_event)
    except TypeError:
        run_city_case(client, config)

if __name__ == "__main__":
    run()
