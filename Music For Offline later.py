
import pyaudiowpatch as pyaudio
import requests
import websocket
import json
import time
import wave
import re
import os
import threading
# too much import god this was a mistake
#open weebside with this code in cmd
# start "" "%LOCALAPPDATA%\Programs\Opera GX\opera.exe" --remote-debugging-port=9222
# i dont know what this number means but dont change
OUTPUT_FOLDER = "Nagrania"
CHUNK = 1024
CHECK_INTERVAL = 0.05
#0,5 is 500ms now i know
DEBUG_PORT = 9222

os.makedirs(OUTPUT_FOLDER, exist_ok=True)


# youtube reading dont question it
def safe_filename(name):
    name = re.sub(r'[\\/:*?"<>|]', '', name)
    return name[:120].strip() or "nagranie"


def find_youtube_tab():
    try:
        tabs = requests.get(
            f"http://127.0.0.1:{DEBUG_PORT}/json",
            timeout=2
        ).json()

        for tab in tabs:
            if (
                tab.get("type") == "page"
                and "youtube.com" in tab.get("url", "")
                and tab.get("webSocketDebuggerUrl")
            ):
                return tab

    except Exception:
        pass

    return None
def get_video_info(tab):
    ws = None
    try:
        ws = websocket.create_connection(
            tab["webSocketDebuggerUrl"],
            timeout=3,
            suppress_origin=True
        )
#i hate this class this one too way to long
        command = {
            "id": 1,
            "method": "Runtime.evaluate",
            "params": {
                "expression": """
                    (() => {
                        const video = document.querySelector('video');

                        if (!video || !Number.isFinite(video.duration))
                            return null;

                        return {
                            duration: video.duration,
                            currentTime: video.currentTime,
                            paused: video.paused,
                            ended: video.ended,
                            title: document.title,
                            url: location.href
                        };
                    })()
                """,
                "returnByValue": True
            }
        }
        ws.send(json.dumps(command))
        while True:
            response = json.loads(ws.recv())

            if response.get("id") == 1:
                return (
                    response.get("result", {})
                    .get("result", {})
                    .get("value")
                )
    except Exception:
        return None
    finally:
        if ws:
            ws.close()
# Reused code with twists
p = pyaudio.PyAudio()
device = p.get_default_wasapi_loopback()
channels = device["maxInputChannels"]
rate = int(device["defaultSampleRate"])
sample_width = p.get_sample_size(pyaudio.paInt16)
print("Urządzenie:", device["name"])
print("Kanały:", channels)
print("Próbkowanie:", rate)
stream = p.open(
    format=pyaudio.paInt16,
    channels=channels,
    rate=rate,
    input=True,
    input_device_index=device["index"],
    frames_per_buffer=CHUNK
)
frames = []
frames_lock = threading.Lock()
recording_event = threading.Event()
stop_audio_thread = threading.Event()
session_active = False
current_title = "nagranie"
# other recording since timing for how long didnt work
def audio_worker():
    global frames
    print("[AUDIO] Wątek nagrywania uruchomiony")
    while not stop_audio_thread.is_set():
        try:
            data = stream.read(
                CHUNK,
                exception_on_overflow=False
            )
            if recording_event.is_set():
                with frames_lock:
                    if recording_event.is_set():
                        frames.append(data)
        except Exception as e:
            print("[AUDIO ERROR]", e)
            time.sleep(0.1)
            # times this appear 12 times i think. lost count after 3

audio_thread = threading.Thread(
    target=audio_worker,
    daemon=True
)
audio_thread.start()
# settings for video
def start_recording(title):
    global frames, session_active, current_title
    with frames_lock:
        frames = []
    current_title = title
    session_active = True
    recording_event.set()
    print("\n[NAGRYWANIE ROZPOCZĘTE]")
    print("Film:", title)
def resume_recording():
    recording_event.set()
    print("[WZNOWIENIE NAGRYWANIA]")
def pause_recording():
    recording_event.clear()
    print("[PAUZA - AUDIO WSTRZYMANE]")
def save_recording():
    global frames, session_active
    if not session_active:
        return
    recording_event.clear()
    with frames_lock:
        saved_frames = frames.copy()
        frames = []
    session_active = False
    if not saved_frames:
        print("[INFO] Brak danych audio")
        return
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    filename = (
        safe_filename(current_title)
        + "_"
        + timestamp
        + ".wav"
    )
    filepath = os.path.join(
        OUTPUT_FOLDER,
        filename
    )
    with wave.open(filepath, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(rate)
        wf.writeframes(b"".join(saved_frames))
    print("\n[ZAPISANO WAV]")
    print(filepath)
    print("Próbki:", len(saved_frames))
# main loop
#idk how to set time correcly for stop and resume i quess by feel like
current_video = None

print("=" * 50)
print("YOUTUBE AUTO AUDIO RECORDER")
print("=" * 50)

print("Oczekiwanie na film...")
print("CTRL+C - zakończenie programu")
try:
    while True:
        tab = find_youtube_tab()
        if tab:
            info = get_video_info(tab)
            if info:
                video_id = info["url"]
                title = info["title"]
                # Find new video
                if video_id != current_video:
                    if session_active:
                        save_recording()
                    current_video = video_id
                    current_title = title
                    print("\n[NOWY FILM]")
                    print(title)
                # Video endned
                if info["ended"]:
                    if session_active:
                        print("[FILM ZAKOŃCZONY]")
                        save_recording()
                # FILM ODTWARZANY
                elif not info["paused"]:
                    if not session_active:
                        start_recording(title)
                    elif not recording_event.is_set():
                        resume_recording()
                # PAUZA
                else:
                    if session_active and recording_event.is_set():
                        pause_recording()
            else:
                pause_recording()
        else:
            pause_recording()
        time.sleep(CHECK_INTERVAL)


except KeyboardInterrupt:
    print("\n[ZAMYKANIE PROGRAMU]")


finally:
    recording_event.clear()
    stop_audio_thread.set()
    audio_thread.join(timeout=3)
    if session_active:
        save_recording()
    stream.stop_stream()
    stream.close()
    p.terminate()
    print("[PROGRAM ZAKOŃCZONY]")
#duck i sooo tired