import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from common.config_loader import load_config
from highway.base_highway import run_highway_case
import carla

def run(stop_event=None):
    client = carla.Client('127.0.0.1', 2000)
    client.set_timeout(20.0)
    config_file = os.path.join(os.path.dirname(__file__), "config", "case_2.yaml")
    config = load_config(config_file)
    try:
        run_highway_case(client=client, config=config, stop_event=stop_event)
    except TypeError:
        run_highway_case(client, config)

if __name__ == "__main__":
    run()
