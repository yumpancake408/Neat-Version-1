import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

import schools_management as sch

if __name__ == "__main__":
    print("This module is designed to be used, not called directly. The application will now close.")
    #sys.exit()
BASE_DIR = Path(__file__).resolve().parent

CONTENT_DIR = BASE_DIR / "data" / "content_packs" / "Base_packs"
MODIFY_DIR = BASE_DIR / "content_packs" / "modify"

def gen_pack_index():
    """Build a record of all base packs and their lessons.

    Returns:
        dict: A report containing each content pack and its lessons.
    """
    base_pack_dir = CONTENT_DIR
    if not base_pack_dir.exists():
        # Backwards compatibility with older structure.
        legacy_dir = BASE_DIR / "content_packs" / "Base_packs"
        if legacy_dir.exists():
            base_pack_dir = legacy_dir

    report = {
        "generated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "base_pack_dir": str(base_pack_dir),
        "pack_count": 0,
        "packs": [],
    }

    if not base_pack_dir.exists():
        report["error"] = f"Base packs directory not found: {base_pack_dir}"
        return report

    for pack_dir in sorted([p for p in base_pack_dir.iterdir() if p.is_dir()], key=lambda p: p.name.lower()):
        index_path = pack_dir / "index.json"
        pack_record = {
            "pack_folder": pack_dir.name,
            "pack_name": pack_dir.name,
            "pack_about": "",
            "index_file": str(index_path),
            "lessons": [],
            "errors": [],
        }

        if not index_path.exists():
            pack_record["errors"].append("index.json not found")
            report["packs"].append(pack_record)
            continue

        try:
            with open(index_path, "r", encoding="utf-8") as f:
                index_data = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            pack_record["errors"].append(f"Failed to read index.json: {exc}")
            report["packs"].append(pack_record)
            continue

        pack_record["pack_name"] = index_data.get("name", pack_dir.name)
        pack_record["pack_about"] = index_data.get("about", "")
        lesson_map = index_data.get("lessons", {})

        if not isinstance(lesson_map, dict):
            pack_record["errors"].append("Invalid lessons structure in index.json (expected object)")
            lesson_map = {}

        for lesson_id, lesson_file in lesson_map.items():
            lesson_path = pack_dir / str(lesson_file)
            lesson_record = {
                "lesson_id": str(lesson_id),
                "lesson_file": str(lesson_file),
                "lesson_name": str(lesson_file),
                "topic_count": 0,
                "topics": [],
            }

            if not lesson_path.exists():
                lesson_record["error"] = f"Lesson file not found: {lesson_file}"
                pack_record["lessons"].append(lesson_record)
                continue

            try:
                with open(lesson_path, "r", encoding="utf-8") as f:
                    lesson_data = json.load(f)
            except (OSError, json.JSONDecodeError) as exc:
                lesson_record["error"] = f"Failed to read lesson JSON: {exc}"
                pack_record["lessons"].append(lesson_record)
                continue

            lesson_record["lesson_name"] = lesson_data.get("name", str(lesson_file))

            structure = lesson_data.get("structure", {})
            if isinstance(structure, dict):
                topics = []
                for topic_id, topic_file in structure.items():
                    topics.append(
                        {
                            "topic_id": str(topic_id),
                            "topic_file": str(topic_file),
                        }
                    )
                lesson_record["topics"] = topics
                lesson_record["topic_count"] = len(topics)

            pack_record["lessons"].append(lesson_record)

        report["packs"].append(pack_record)

    report["pack_count"] = len(report["packs"])
    return report


def format_pack_report(pack_index):
    #This allows me to see if the program can read lesson and pack data properly.
    if not pack_index:
        return "No pack data available."

    lines = [
        f"Content packs found: {pack_index.get('pack_count', 0)}",
    ]

    for pack in pack_index.get("packs", []):
        lines.append(f"- {pack.get('pack_name', 'Unknown')} (folder: {pack.get('pack_folder', 'Unknown')})")

        lessons = pack.get("lessons", [])
        if not lessons:
            lines.append("  lessons: none")
        else:
            for lesson in lessons:
                lesson_id = lesson.get("lesson_id", "?")
                lesson_name = lesson.get("lesson_name", "Unknown lesson")
                lines.append(f"  lesson {lesson_id}: {lesson_name}")

        for error in pack.get("errors", []):
            lines.append(f"  error: {error}")

    return "\n".join(lines)


print(format_pack_report(gen_pack_index()))