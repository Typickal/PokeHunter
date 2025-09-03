import requests
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
from tqdm import tqdm
import signal
import sys

# --- Configuration ---
MAX_ID = 1025
THREADS = 10
MAX_REQUESTS_PER_SEC = 1.5
MAX_RETRIES = 3

# --- Determine base folder (one level above scripts) ---
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SPRITES_DIR = os.path.join(BASE_DIR, "sprites")
HOME_DIR = os.path.join(SPRITES_DIR, "home")
HOME_SHINY_DIR = os.path.join(SPRITES_DIR, "home_shiny")
LOG_FILE = os.path.join(SPRITES_DIR, "download_log.txt")

# --- Create folders ---
os.makedirs(HOME_DIR, exist_ok=True)
os.makedirs(HOME_SHINY_DIR, exist_ok=True)

# --- Globals ---
lock = Lock()
last_request_time = 0
stop_flag = False

# --- Graceful exit ---
def signal_handler(sig, frame):
    global stop_flag
    stop_flag = True
    print("\nGraceful exit requested. Waiting for threads to finish...")
signal.signal(signal.SIGINT, signal_handler)

# --- Rate-limited GET request ---
def rate_limited_get(url):
    global last_request_time
    with lock:
        now = time.time()
        elapsed = now - last_request_time
        wait_time = max(0, (1 / MAX_REQUESTS_PER_SEC) - elapsed)
        if wait_time > 0:
            time.sleep(wait_time)
        response = requests.get(url)
        last_request_time = time.time()
    return response

# --- Logging ---
def log_message(msg):
    with lock:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(msg + "\n")

# --- Download a single Pokémon's sprites ---
def download_sprite(pid):
    if stop_flag:
        log_message(f"Skipped {pid} (exit requested)")
        return [f"Skipped {pid}"]

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            url = f"https://pokeapi.co/api/v2/pokemon/{pid}"
            data = rate_limited_get(url).json()
            name = data["name"]

            home_sprites = data["sprites"]["other"]["home"]
            front_default = home_sprites.get("front_default")
            front_shiny = home_sprites.get("front_shiny")

            results = []

            # Default sprite
            if front_default:
                filepath = os.path.join(HOME_DIR, f"{name}.png")
                if not os.path.exists(filepath):
                    img_data = rate_limited_get(front_default).content
                    with open(filepath, "wb") as f:
                        f.write(img_data)
                    results.append(f"{name} default")
                    log_message(f"Downloaded default: {name}")
                else:
                    log_message(f"Skipped (exists) default: {name}")

            # Shiny sprite
            if front_shiny:
                filepath = os.path.join(HOME_SHINY_DIR, f"{name}_shiny.png")
                if not os.path.exists(filepath):
                    img_data = rate_limited_get(front_shiny).content
                    with open(filepath, "wb") as f:
                        f.write(img_data)
                    results.append(f"{name} shiny")
                    log_message(f"Downloaded shiny: {name}")
                else:
                    log_message(f"Skipped (exists) shiny: {name}")

            return results

        except Exception as e:
            if attempt < MAX_RETRIES:
                time.sleep(1)
            else:
                log_message(f"Failed {pid} after {MAX_RETRIES} attempts: {e}")
                return [f"Failed {pid}"]

# --- Main execution ---
if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=THREADS) as executor:
        futures = {executor.submit(download_sprite, pid): pid for pid in range(1, MAX_ID + 1)}

        try:
            for f in tqdm(as_completed(futures), total=MAX_ID, desc="Downloading Pokémon sprites"):
                _ = f.result()
        except KeyboardInterrupt:
            stop_flag = True
            print("\nCtrl+C detected. Exiting gracefully...")
            executor.shutdown(wait=True)
            sys.exit()
