import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from common.config_loader import load_config
from highway.base_highway import run_highway_case
import carla

def run(stop_event=None):
    """
    This function is called by run_interactive.py
    :param stop_event: Optional threading.Event to allow stopping the scenario
    """
    client = carla.Client('127.0.0.1', 2000)
    client.set_timeout(20.0)

    config_file = os.path.join(os.path.dirname(__file__), "config", "case_1.yaml")
    config = load_config(config_file)

    # run_highway_case can optionally accept a stop_event
    try:
        run_highway_case(client=client, config=config, stop_event=stop_event)
    except TypeError:
        # For backward compatibility if stop_event is not supported
        print("Starting without stop event!")
        run_highway_case(client, config)


# Keep a standard main() for direct script execution
if __name__ == "__main__":
    run()
