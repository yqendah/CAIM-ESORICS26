# Context-Aware Impact Estimation and Adaptive Mitigation for Vehicular Security

This repository provides the software artifact accompanying the paper:  
**_“Context-Aware Impact Estimation and Adaptive Mitigation for Vehicular Security.”_**

The artifact implements a **a dynamic automotive impact assessment and mitigation framework** integrated with the [CARLA Simulator](https://carla.org/). It demonstrates context-aware attack execution, dynamic risk evaluation, and adaptive mitigation in realistic vehicular environments.

---

## Overview

The framework enables to:
1. Simulate vehicular attack scenarios.
2. Evaluate dynamic risk evolution during operation.
3. Automatically trigger adaptive mitigation based on current context and system response.
4. Observe the process in through four coordinated modules:
     - **CARLA server** – runs the simulated environment.
     - **Scenario executor** – defines city/highway driving conditions.
     - **Attack launcher** – injects attacks during simulation.
     - **Risk monitor** – find the most relevant and critical damage scenario, evaluates impact and triggers mitigation.

---

##  Directory Structure
```plaintext
├── attacks/  
│ ├── attack_manager.py # Manages and executes attack routines  
│ ├── remote_launcher.py # Interface for launching and controlling attacks  
│  
├── city/  
│ ├── bas_city.py # Base city scenario handler  
│ ├── case_1_daytime_low_traffic.py  
│ ├── case_2_rainy_traffic.py  
│ ├── case_3_rainy_night.py  
│ └── config/  
│ ├── case_1.yaml  
│ ├── case_2.yaml  
│ ├── case_3.yaml  
│  
├── highway/  
│ ├── bas_highway.py # Base highway scenario handler  
│ ├── case_1_clear_day.py  
│ ├── case_2_night_fog.py  
│ ├── case_3_rainy_traffic.py  
│ └── config/  
│ ├── case_1.yaml  
│ ├── case_2.yaml  
│ ├── case_3.yaml  
│  
├── risk/  
│ ├── attacks.json # Attack descriptions and parameters  
│ ├── damage_scenarios.json # Impact mapping for damage estimation  
│ ├── dli.json # Damage Likelihood Indicators  
│ ├── mitigation.json # Mitigation strategies and metadata  
│ ├── mitigations.py # Implementation of mitigation actions  
│ └── risk_monitor.py # Real-time risk evaluation and mitigation trigger  
│  
├── run_interactive.py # Standalone runner for testing  
├── start_all.sh # Entry point script for automated startup
```
---

## Prerequisites

### 1. Install CARLA Simulator
The artifact requires **CARLA** to simulate realistic driving environments.

Follow the official installation guide:  
> CARLA Team. *CARLA Simulator Documentation: Quick Start Guide*. 2025.  
> [https://carla.readthedocs.io/en/latest/start_quickstart/](https://carla.readthedocs.io/en/latest/start_quickstart/)

After installation, verify CARLA by running:

```bash
./CarlaUE4.sh -quality-level=Epic
```
Keep note of the CARLA root directory path (you will need it later).

### 2.  Python Environment
You need Python 3.8+ with the following dependencies:
```bash
pip install carla==0.9.15 numpy psutil tqdm pyyaml
```

Adjust the CARLA version to match your installation.

3. First: Start the virtual machine if needed.
source /carla_venv/bin/activate
Second: Command to start the project
./start_all.sh --carla-root /home/yaman/Documents/CARLA_temp/backup/CARLA_Latest --tmux --python python3


---
## Running the Implementation
Once CARLA is installed, navigate to the artifact root directory (where `start_all.sh` is located) and run:

```bash
./start_all.sh --carla-root /path/to/Carla [--tmux] [--python python3]
```
This script automatically:
1. Starts the **CARLA server**.
2.   Launches **three coordinated terminals** (or `tmux` panes if `--tmux` is used):
   
    -   CARLA Server Terminal, which run the CARLA simulation backend.
   
    -   Scenario Terminal, which execute one of the city/highway driving cases.
   
    -   Attack Executor Terminal, which launch attacks in real time.
   
    -   Risk Monitor Terminal, which predict damage scenario, evaluates their impact and trigger mitigations.
        
A sample startup screen will show all four modules running in coordination.

---

## Demonstration Video
A demonstration video is provided for the scenario:  
**“Highway – Clear Day”** (`highway/case_1_clear_day.py`).

[[Watch the demo]](video/highway_clear_day_demo.mp4)

> **Note:** Click the image above to play the video in your browser.

The video illustrates:
- The vehicle driving autonomously under normal conditions.
- An attack being launched (e.g., GPS spoofing or CAN flooding).
- The **risk monitor** detecting increased risk and applying mitigation.
- Safe vehicle behavior being restored in real time.

---

## Example Workflow
-   **Start all modules:**
    
    `./start_all.sh --carla-root ~/CARLA_0.9.15 --tmux` 
    
-   **In the Attack Executor window:**
    
    -   Select and start an attack (e.g., `GPS Spoofing`, `CAN Flooding`).
        
-   **In the Risk Monitor window:**
    
    -   Observe messages such as:
        
        `[INFO] Attack started: GPS Spoofing
         [EVENT] Risk threshold exceeded → applying M019 Secure Boot Verification
         [ACTION] Mitigation executed successfully.` 

- First: Start the virtual machine if needed.
source /carla_venv/bin/activate
Second: Command to start the project
./start_all.sh --carla-root /home/yaman/Documents/CARLA_temp/backup/CARLA_Latest --tmux --python python3

**In the Scenario window:**

-   Watch the CARLA vehicle respond dynamically to attacks and mitigations.

---
