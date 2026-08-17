import importlib
import threading
import sys

# Define all scenarios with display names and their import paths
SCENARIOS = {
    "1": ("Highway - Clear Day", "highway.case_1_clear_day"),
    "2": ("Highway - Foggy Night", "highway.case_2_night_fog"),
    "3": ("Highway - Rainy", "highway.case_2_rainy_traffic"),
    "4": ("City - Light Traffic", "city.case_1_daytime_low_traffic"),
    "5": ("City - Rainy Traffic", "city.case_2_rainy_traffic"),
    "6": ("City - Rainy Night", "city.case_3_rainy_night"),
}


def list_scenarios():
    print("\n Available Scenarios:")
    for key, (name, _) in SCENARIOS.items():
        print(f" {key}. {name}")
    print(" 0. Exit")


def run_scenario(scenario_key, stop_event):
    name, module_path = SCENARIOS[scenario_key]
    print(f"\n[INFO] Loading scenario: {name}")
    module = importlib.import_module(module_path)

    try:
        module.run(stop_event=stop_event)
    except TypeError:
        module.run()
    except KeyboardInterrupt:
        print(f"\n[INFO] Scenario '{name}' interrupted by user.")


def main():
    print("Interactive CARLA Scenario Runner")

    while True:
        list_scenarios()
        choice = input("\nSelect a scenario to run: ").strip()

        if choice == "0":
            print("Exiting simulation framework.")
            sys.exit(0)

        if choice not in SCENARIOS:
            print("Invalid selection. Try again.")
            continue

        stop_event = threading.Event()
        scenario_thread = threading.Thread(target=run_scenario, args=(choice, stop_event))
        scenario_thread.start()

        print("\n[INFO] Scenario running. Type 'stop' to end it early or 'exit' to quit framework.")
        while scenario_thread.is_alive():
            cmd = input("> ").strip().lower()
            if cmd == "stop":
                print("[INFO] Stopping current scenario...")
                stop_event.set()
                scenario_thread.join()
                print("[INFO] Scenario stopped.")
                break
            elif cmd == "exit":
                print("[INFO] Exiting simulation framework...")
                stop_event.set()
                scenario_thread.join()
                sys.exit(0)

        if scenario_thread.is_alive():
            scenario_thread.join()

        print("\n[INFO] Ready for the next scenario.\n")


if __name__ == "__main__":
    main()
