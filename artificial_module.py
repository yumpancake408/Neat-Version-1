import json
import queue
from pathlib import Path
from threading import Thread, Lock

from ollama import chat


SLEEP_TIME = 0
MODEL = "llama3.2:1b"
ANALYST_PROMPT = """You are an Analyst and will only reply in the following formatting:
{"classes": {"name": "name", "students": {"username": {"usernumber": 0, "ai_rating": 0.0}}}}
following standard JSON formatting. DO NOT HALLUCINATE RESULTS. You will analyse the given data and compare between students to determine who is more likely to use AI.
You have a very slight bias to trust students. Your estimate will not be treated as pure evidence."""

_queue: queue.Queue = queue.Queue()
_lock = Lock()
_worker: Thread | None = None


def ai_ohno(msg, e):
    print(f"@oh no Error | Recovered by ignoring | {msg} | {e}")


def add_content(path: Path):
    """Load a JSON file and queue it, then make sure the worker is running."""
    if not path.exists():
        ai_ohno("Error in add_content", "Path does not exist.")
        return

    try:
        with open(path, "r", encoding="utf-8") as f:
            item = json.load(f)
    except Exception as ex:
        ai_ohno("Error in add_content, JSON loading", ex)
        return

    _queue.put_nowait(item)
    print(f"Queued item. Queue size: {_queue.qsize()}")
    trigger_thread()


def submitter_timer():
    """Worker loop: block until an item arrives, then ask the model about it."""
    while True:
        try:
            item = _queue.get()  #blocks until something is queued
        except KeyboardInterrupt:
            return

        text = json.dumps(item, indent=2)
        prompt = (
            "Analyse the following school markbook data and rate each student's "
            "likelihood of AI use.\n\n" + text
        )

        try:
            print("Thinking...")
            response = chat(
                model=MODEL,
                messages=[
                    {"role": "system", "content": ANALYST_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                format="json",
            )
            raw = response.message.content
            print(raw)
            write_output_to_file(parse_output(raw))
        except Exception as ex:
            ai_ohno("Error calling the model", ex)
        finally:
            _queue.task_done()

        if SLEEP_TIME:
            import time
            time.sleep(SLEEP_TIME)


def parse_output(output: str) -> list:
    """Pull the JSON object out of the model's reply, tolerating extra prose."""
    start = output.find("{")
    end = output.rfind("}")
    if start == -1 or end == -1:
        ai_ohno("parse_output", "No JSON object found in reply.")
        return []

    try:
        data = json.loads(output[start:end + 1])
    except json.JSONDecodeError as ex:
        ai_ohno("parse_output, invalid JSON", ex)
        return []

    classes = data.get("classes", {})
    students = classes.get("students", {}) if isinstance(classes, dict) else {}
    if not isinstance(students, dict):
        return []

    return [
        {"username": name, **info}
        for name, info in students.items()
        if isinstance(info, dict)
    ]


def write_output_to_file(objects: list):
    if not objects:
        return
    out = Path(__file__).parent / "ratings.json"
    try:
        out.write_text(json.dumps(objects, indent=2), encoding="utf-8")
        print(f"Wrote {len(objects)} rating(s) to {out}")
    except Exception as ex:
        ai_ohno("write_output_to_file", ex)


def trigger_thread():
    """Start the worker exactly once."""
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = Thread(target=submitter_timer, daemon=True)
            _worker.start()
            print("AI thread started.")

#WHEN LINUXIFY FIX PATHS
if __name__ == "__main__":
    url = (
        Path(__file__).resolve().parent
        / "data"
        / "schools"
        / "0"
        / "markbook"
        / "posts"
        / "2e78112fcd914184879983dd9fee3d0f.json"
    )
    add_content(url)
    try:
        _queue.join()  # wait for all queued work to finish
    except KeyboardInterrupt:
        print("\nStopped.")
