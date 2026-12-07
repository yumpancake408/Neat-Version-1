

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock



#a single Flask process can receive two events close together. The lock keeps
#read-modify-write operations from overwriting one another etc
_WRITE_LOCK = Lock()

def _timestamp():
    #stores time records so records from different students can be compared consistently and fed to APIs.
    #I found that databases expect UTC and GMT would cause issues if students somehow completed tasks during the hour when it changes because of daylight savings
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _safe_activity_id(activity): #I figured out that 
    #Folder names cannot contain some path characters therefore this is required to stop errors. (took me so longgg...)
    raw_value = f"{activity['pack_folder']}__{activity['lesson_file']}"
    return re.sub(r"[^A-Za-z0-9._-]+", "_", raw_value).strip("_")


def _read_json(path, default):
    #Missing or damaged records should not crash a student lesson. Returning
    #the default also lets the logger create a fresh record when needed.
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
            return value if isinstance(value, dict) else default
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path, data):
    #Write beside the final file and replace it only after the JSON is closed.
    #This reduces the chance of leaving a half-written markbook file behind.
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    with temporary_path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    temporary_path.replace(path)


def _post_path(school_id, post_id, base_dir):
    #One post file contains the teacher-facing assignment markbook.
    return Path(base_dir) / "data" / "schools" / str(school_id) / "markbook" / "posts" / f"{post_id}.json"


def _activity_path(school_id, class_id, activity, base_dir):
    #One activity file contains reusable progress for every student in a class.
    return Path(base_dir) / "data" / "schools" / str(school_id) / "markbook" / "classes" / str(class_id) / "activities" / f"{_safe_activity_id(activity)}.json"


def collect_markbook_rows(school_id, classes, students, base_dir):
    """Collect the existing activity records in the shape used by markbook.html."""
    class_names = {str(item["id"]): item["name"] for item in classes}
    student_names = {str(item["id"]): item["username"] for item in students}
    posts_dir = Path(base_dir) / "data" / "schools" / str(school_id) / "markbook" / "posts"
    rows = {}
    lessons = {}

    if not posts_dir.exists():
        return [], []

    for post_path in sorted(posts_dir.glob("*.json")):
        post_record = _read_json(post_path, {})
        activities = post_record.get("assignment_activities", [])
        if not isinstance(activities, list):
            continue

        for activity in activities:
            if not isinstance(activity, dict):
                continue
            class_id = str(activity.get("class_id", ""))
            lesson_file = activity.get("lesson_file")
            if class_id not in class_names or not lesson_file:
                continue

            activity_key = _safe_activity_id(activity)
            lessons[lesson_file] = {
                "lesson_file": lesson_file,
                "lesson_name": activity.get("lesson_name") or lesson_file,
            }
            for student_id, student_record in post_record.get("students", {}).items():
                if str(student_id) not in student_names:
                    continue
                activity_record = (
                    student_record.get("activities", {}).get(activity_key, {})
                    if isinstance(student_record, dict)
                    else {}
                )
                row_key = (str(student_id), class_id, lesson_file)
                row = rows.setdefault(
                    row_key,
                    {
                        "student_id": student_id,
                        "student_name": student_names[str(student_id)],
                        "class_id": class_id,
                        "class_name": class_names[class_id],
                        "activity": lesson_file,
                        "progress": 0,
                        "completed_at": None,
                        "suspected_ai": False,
                        "seen": False,
                    },
                )
                if activity_record.get("completed"):
                    row["progress"] = 100
                    row["completed_at"] = activity_record.get("completed_at")
                elif activity_record.get("opened"):
                    row["progress"] = max(row["progress"], 50)

    return list(rows.values()), list(lessons.values())


def _student_record(record, student_id):
    #setdefault makes this function safe for the first event from a student
    #and preserves existing results for later events otherwise corruption may occur and resuming/repeating a task would mess up updating order.
    return record.setdefault("students", {}).setdefault(
        str(student_id),
        {
            "opened": False,
            "opened_at": None,
            "last_seen_at": None,
            "completed": False,
            "completed_at": None,
            "score": None,
            "max_score": None,
            "time_spent_seconds": 0,
            "activities": {},
        },
    )


def record_event(event, base_dir):
    """Apply one event to both JSON views of the same student activity.

    The post record answers: "How is this student doing on this assignment?"
    The class activity record answers: "How is this student doing on this
    lesson activity generally?"
    """
    for field in ("school_id", "student_id", "event_type"):
        if event.get(field) in (None, ""):
            raise ValueError(f"{field} is required")

    #Reject unknown event names early so the JSON schematics stays safe.
    event_type = str(event["event_type"])
    if event_type not in {"post_opened", "activity_opened", "activity_completed"}:
        raise ValueError("Unsupported markbook event type")

    #The flask server normally supplies the timestamp. An optional supplied value
    #makes deterministic tests and imported historical events possible which is crucial for the markbook logic.
    timestamp = str(event.get("occurred_at") or _timestamp())
    activity = event.get("activity") or {}
    if event_type != "post_opened" and (
        not event.get("post_id") or not event.get("class_id")
        or not activity.get("pack_folder") or not activity.get("lesson_file")
    ):
        raise ValueError("Activity identity is required")

    with _WRITE_LOCK:
        post_path = _post_path(event["school_id"], event.get("post_id", "unknown"), base_dir)
        #Load or initialise the assignment-level document before changing it.
        post_record = _read_json(
            post_path,
            {
                "schema_version": 1,
                "post_id": event.get("post_id"),
                "school_id": event["school_id"],
                "created_at": timestamp,
                "updated_at": timestamp,
                "assignment_activities": event.get("assignment_activities", []),
                "students": {},
            },
        )
        post_record["updated_at"] = timestamp
        post_student = _student_record(post_record, event["student_id"])

        if event_type == "post_opened":
            #The first post-open event records the assignment definition that
            #will later be used to calculate the student's overall status.
            if isinstance(event.get("assignment_activities"), list):
                post_record["assignment_activities"] = event["assignment_activities"]
            post_student["opened"] = True
            post_student["opened_at"] = post_student["opened_at"] or timestamp
            post_student["last_seen_at"] = timestamp
            post_student["status"] = "in_progress"
            _write_json(post_path, post_record)
            return post_record

        #Both JSON documents use the same key so the records can be compared.
        activity_key = _safe_activity_id(activity)
        post_activity = post_student["activities"].setdefault(
            activity_key,
            {"activity": activity, "opened": False, "opened_at": None, "completed": False, "completed_at": None, "score": None, "max_score": None, "time_spent_seconds": 0},
        )
        class_path = _activity_path(event["school_id"], event["class_id"], activity, base_dir)
        #The class document is separate from the post document because the
        #same lesson activity can appear in several assignment posts.
        class_record = _read_json(
            class_path,
            {
                "schema_version": 1,
                "school_id": event["school_id"],
                "class_id": event["class_id"],
                "activity": activity,
                "created_at": timestamp,
                "updated_at": timestamp,
                "students": {},
            },
        )
        class_record["updated_at"] = timestamp
        class_student = _student_record(class_record, event["student_id"])
        class_activity = class_student["activities"].setdefault(activity_key, {})

        if event_type == "activity_opened":
            #Opening is deliberately different from completion: a teacher can
            #see that a student started work without treating it as submitted.
            for target in (post_activity, class_activity):
                target["opened"] = True
                target["opened_at"] = target.get("opened_at") or timestamp
            post_student["status"] = "in_progress"
        else:
            #Completion currently receives quiz results from the lesson player.
            #Written/manual marking can later use the same event shape.
            for target in (post_activity, class_activity):
                target.update(
                    {
                        "opened": True,
                        "completed": True,
                        "completed_at": timestamp,
                        "score": event.get("score"),
                        "max_score": event.get("max_score"),
                        "time_spent_seconds": int(event.get("time_spent_seconds") or 0),
                    }
                )
            class_student["completed"] = True
            class_student["completed_at"] = timestamp

            #An assignment is complete only when every required linked activity
            #has a completed record. This prevents one quiz completing a multi-
            #activity assignment by accident.
            required_keys = {
                _safe_activity_id(item)
                for item in post_record.get("assignment_activities", [])
                if isinstance(item, dict) and item.get("pack_folder") and item.get("lesson_file")
            }
            completed_keys = {
                key for key, value in post_student["activities"].items()
                if value.get("completed")
            }
            post_student["status"] = "completed" if required_keys and required_keys.issubset(completed_keys) else "in_progress"

        #Both writes happen after all calculations, so each event produces a
        #consistent snapshot of the post and class activity views.
        _write_json(post_path, post_record)
        _write_json(class_path, class_record)
        return post_record

class pdf: #pypdf
    def __init__(self, username, ):
        self.name = username