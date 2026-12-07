import json
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path

import schools_management as sch

# Every designer stage is JSON content stored behind the non-JSON .quiz extension.
DESIGNER_STAGE_EXTENSION = ".quiz"
DESIGNER_MAX_IMAGES = 3
DESIGNER_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}

if __name__ == "__main__":
    print("This module is designed to be used, not called directly. The application will now close.")
    sys.exit()


def _read_json_file(path):
    """Read JSON files with UTF-8 BOM tolerance."""
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def _designer_stage_filename(file_name):
    """Return the safe, canonical filename used for a designer stage."""
    path = Path(str(file_name)).name
    if path.lower().endswith(".json"):
        path = path[:-5] + DESIGNER_STAGE_EXTENSION
    if not path.lower().endswith(DESIGNER_STAGE_EXTENSION):
        path += DESIGNER_STAGE_EXTENSION
    return path


def _designer_stage_data(content, file_name):
    """Parse a designer stage and retain Markdown text inside its JSON payload."""
    try:
        data = json.loads(str(content).lstrip("\ufeff"))
    except json.JSONDecodeError:
        data = {"type": "text", "title": Path(file_name).stem, "text": str(content)}

    if not isinstance(data, dict):
        raise ValueError(f"Stage {file_name} must contain a JSON object.")

    data["type"] = str(data.get("type", "text"))
    data["title"] = str(data.get("title", ""))
    data["text"] = str(data.get("text", ""))
    images = data.get("images", {})
    if isinstance(images, list):
        images = {str(index + 1): value for index, value in enumerate(images)}
    if not isinstance(images, dict):
        images = {}
    data["images"] = {str(key): str(value) for key, value in list(images.items())[:DESIGNER_MAX_IMAGES] if value}
    return data


class post_manager:
    def __init__(self, school_folder_id, school_name, account_name, account_tier, base_dir=None):
        print(f"Starting Post Manager for {account_name} where school is {school_name}-ID{school_folder_id} at level {account_tier}")
        self.base_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
        self.data_dir = self.base_dir / "data"
        self.school_folder_id = int(school_folder_id)
        self.school_name = school_name
        self.account_name = account_name
        self.account_tier = account_tier
        self.local_dir = self.data_dir / "schools" / f"{self.school_folder_id}"
        self.posts_dir = self.local_dir / "posts"
        self.lessons_dir = self.local_dir / "lessons"
        self.cards_dir = self.local_dir / "cards"
        self.files_dir = self.local_dir / "files"
        self.accounts_db = self.local_dir / "Accounts.db"
        self.encryption = self.local_dir / "safeteehee.michael_jackson"
        self.posts_dir.mkdir(parents=True, exist_ok=True)
        self.lessons_dir.mkdir(parents=True, exist_ok=True)
        self.cards_dir.mkdir(parents=True, exist_ok=True)
        self.files_dir.mkdir(parents=True, exist_ok=True)
        print("Operation Started succesfully.")

    def to_session_data(self):
        return {
            "school_folder_id": self.school_folder_id,
            "school_name": self.school_name,
            "account_name": self.account_name,
            "account_tier": self.account_tier,
        }

    @classmethod
    def from_session_data(cls, data, base_dir=None):
        return cls(
            data["school_folder_id"],
            data["school_name"],
            data["account_name"],
            data["account_tier"],
            base_dir=base_dir,
        )

    def new_post(self, content, unique_poster_id, account_tier, title, classes=None, assignment=None, post_type="post", due_date=None):
        class_text = f"and sent to classes {classes}." if classes is not None else "."
        print(f"Post initialising {title}... USER-{unique_poster_id} made a post with '{content}'. They are a {account_tier} {class_text}")
        print(f"manufacturing JSON for post by USER-{unique_poster_id}")
        post_id = uuid.uuid4().hex
        data = {
            "post_id": post_id,
            "title": title,
            "poster_id": unique_poster_id,
            "account_tier": account_tier,
            "content": content,
            "classes": classes if classes is not None else "all",
            "assignment_link": assignment if assignment is not None else None,
            "post_type": post_type,
            "due_date": due_date,
            "created_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "updated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        }
        file_name = f"{post_id}.json"

        print("Saving Data")
        with open(self.posts_dir / file_name, "w", encoding="utf-8") as f:
            json.dump(data, f)

        return post_id

    def _get_post_path(self, post_id):
        if str(post_id).endswith(".json"):
            return self.posts_dir / str(post_id)
        return self.posts_dir / f"{post_id}.json"

    def get_post(self, post_id):
        post_path = self._get_post_path(post_id)
        if not post_path.is_file():
            raise FileNotFoundError(f"Unknown post id: {post_id}")

        return _read_json_file(post_path)

    def save_post(self, post_id, title, content, unique_poster_id, account_tier, classes=None, assignment=None, attachments=None, post_type="post", due_date=None):
        data = {
            "post_id": post_id,
            "title": title,
            "poster_id": unique_poster_id,
            "account_tier": account_tier,
            "content": content,
            "classes": classes if classes is not None else "all",
            "assignment_link": assignment if assignment is not None else None,
            "attachments": attachments if attachments is not None else [],
            "post_type": post_type,
            "due_date": due_date,
            "updated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        }

        post_path = self._get_post_path(post_id)
        if post_path.exists():
            try:
                existing_data = _read_json_file(post_path)
                data["created_at"] = existing_data.get("created_at", data["updated_at"])
            except (OSError, json.JSONDecodeError):
                data["created_at"] = data["updated_at"]
        else:
            data["created_at"] = data["updated_at"]

        with open(post_path, "w", encoding="utf-8") as f:
            json.dump(data, f)

        return post_id

    def store_attachments(self, post_id, uploaded_files):
        destination = self.files_dir / "posts" / str(post_id)
        destination.mkdir(parents=True, exist_ok=True)

        saved_attachments = []
        for upload in uploaded_files:
            if upload is None:
                continue

            filename = getattr(upload, "filename", None)
            if not filename:
                continue

            safe_name = Path(filename).name
            unique_name = f"{uuid.uuid4().hex}_{safe_name}"
            target = destination / unique_name
            upload.save(target)

            saved_attachments.append(
                {
                    "original_name": safe_name,
                    "stored_name": unique_name,
                    "relative_path": str(Path("posts") / str(post_id) / unique_name),
                    "size": target.stat().st_size,
                    "mime_type": getattr(upload, "mimetype", "application/octet-stream"),
                }
            )

        return saved_attachments

    def load_posts(self, account_tier, classes_in):
        files = sorted(self.posts_dir.iterdir()) if self.posts_dir.exists() else []
        return_list = []

        for file in files:
            try:
                data = _read_json_file(file)
            except (OSError, json.JSONDecodeError):
                continue

            post_classes = data.get("classes", "all")
            if account_tier == "student" and post_classes != "all":
                if not classes_in:
                    continue
                if isinstance(post_classes, str):
                    post_classes = [post_classes]
                if not any(class_name in post_classes for class_name in classes_in):
                    continue

            return_list.append(
                [
                    data.get("title"),
                    data.get("content"),
                    data.get("poster_id"),
                    data.get("account_tier"),
                    data.get("classes"),
                    data.get("assignment_link"),
                    data.get("post_id", file.stem),
                    data.get("due_date"),
                    data.get("post_type", "assignment" if data.get("due_date") else "post"),
                    data.get("created_at") or data.get("updated_at"),
                ]
            )

        return return_list

    def delete_post(self, post_id):
        candidate_paths = [self.posts_dir / post_id, self.posts_dir / f"{post_id}.json"]

        for candidate_path in candidate_paths:
            if candidate_path.is_file():
                candidate_path.unlink()
                attachment_folder = self.files_dir / "posts" / candidate_path.stem
                if attachment_folder.exists():
                    for file in attachment_folder.iterdir():
                        if file.is_file():
                            file.unlink()
                    attachment_folder.rmdir()
                return True

        raise FileNotFoundError(f"Unknown post id: {post_id}")


def _base_pack_dir(base_dir=None):
    root = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
    preferred = root / "data" / "content_packs" / "Base_packs"
    if preferred.exists():
        return preferred
    return root / "content_packs" / "Base_packs"


def list_base_pack_lessons(base_dir=None):
    """Return all lesson files listed in each base pack index.json."""
    base_dir_path = _base_pack_dir(base_dir=base_dir)
    if not base_dir_path.exists():
        return []

    lessons = []
    for pack_dir in sorted([p for p in base_dir_path.iterdir() if p.is_dir()], key=lambda p: p.name.lower()):
        index_file = pack_dir / "index.json"
        if not index_file.exists():
            continue

        try:
            index_data = _read_json_file(index_file)
        except (OSError, json.JSONDecodeError):
            continue

        lesson_map = index_data.get("lessons", {})
        if not isinstance(lesson_map, dict):
            continue

        for lesson_id, lesson_file in lesson_map.items():
            lesson_path = pack_dir / str(lesson_file)
            lesson_name = str(lesson_file)
            topic_count = 0
            if lesson_path.exists():
                try:
                    lesson_data = _read_json_file(lesson_path)
                    lesson_name = lesson_data.get("name", lesson_name)
                    structure = lesson_data.get("structure", {})
                    if isinstance(structure, dict):
                        topic_count = len(structure)
                except (OSError, json.JSONDecodeError):
                    pass

            lessons.append(
                {
                    "pack_folder": pack_dir.name,
                    "pack_name": index_data.get("name", pack_dir.name),
                    "lesson_id": str(lesson_id),
                    "lesson_file": str(lesson_file),
                    "lesson_name": lesson_name,
                    "topic_count": topic_count,
                }
            )

    return lessons


def get_base_pack_lesson(pack_folder, lesson_file, base_dir=None):
    """Load a lesson JSON and expand its ordered structure into slide records."""
    base_dir_path = _base_pack_dir(base_dir=base_dir)
    pack_dir = base_dir_path / str(pack_folder)
    lesson_path = pack_dir / str(lesson_file)

    if not lesson_path.exists():
        raise FileNotFoundError(f"Lesson not found: {lesson_path}")

    lesson_data = _read_json_file(lesson_path)

    structure = lesson_data.get("structure", {})
    ordered_items = []
    if isinstance(structure, dict):
        ordered_items = sorted(structure.items(), key=lambda item: int(item[0]) if str(item[0]).isdigit() else str(item[0]))

    files_dir = pack_dir / "files"
    slides = []
    for stage_id, stage_file in ordered_items:
        stage_path = files_dir / str(stage_file)
        slide = {
            "id": str(stage_id),
            "source": str(stage_file),
            "type": "text",
            "title": str(stage_file),
            "text": "",
            "link": "",
            "images": [],
            "questions": [],
        }

        if stage_path.suffix.lower() == ".md":
            try:
                slide["type"] = "markdown"
                slide["title"] = stage_path.stem.replace("_", " ").title()
                slide["text"] = stage_path.read_text(encoding="utf-8")
            except OSError:
                slide["text"] = ""
            slides.append(slide)
            continue

        if stage_path.suffix.lower() == ".quiz":
            try:
                stage_data = _read_json_file(stage_path)
            except (OSError, json.JSONDecodeError):
                slides.append(slide)
                continue

            slide["type"] = stage_data.get("type", "text")
            slide["title"] = stage_data.get("title", slide["title"])
            slide["text"] = stage_data.get("text", "")
            slide["link"] = stage_data.get("link", "")

            raw_images = stage_data.get("images", {})
            if isinstance(raw_images, dict):
                slide["images"] = [img for img in raw_images.values() if img]

            raw_questions = stage_data.get("questions", [])
            if isinstance(raw_questions, list):
                normalized_questions = []
                for idx, question in enumerate(raw_questions, start=1):
                    if not isinstance(question, dict):
                        continue
                    normalized_questions.append(
                        {
                            "id": question.get("id", f"Q{idx}"),
                            "text": question.get("text", ""),
                            "acceptable_answers": question.get("acceptable_answers", []),
                            "options": question.get("options", []),
                        }
                    )
                slide["questions"] = normalized_questions

            slides.append(slide)

    return {
        "pack_folder": pack_folder,
        "lesson_file": lesson_file,
        "lesson_name": lesson_data.get("name", str(lesson_file)),
        "content_pack": lesson_data.get("content_pack", str(pack_folder)),
        "stages": lesson_data.get("stages", ""),
        "slides": slides,
    }


def get_draft_lesson_for_teacher(school_id, class_id, teacher_id, pack_folder, lesson_file, base_dir=None):
    """Load a teacher's draft lesson in the same shape as a published lesson."""
    pack_dir = _draft_pack_dir(school_id, teacher_id, class_id, pack_folder, base_dir=base_dir)
    lesson_path = pack_dir / str(lesson_file)
    if not lesson_path.exists():
        raise FileNotFoundError("Draft lesson not found")

    lesson_data = _read_json_file(lesson_path)
    structure = lesson_data.get("structure", {})
    ordered_items = sorted(
        structure.items(),
        key=lambda item: int(item[0]) if str(item[0]).isdigit() else str(item[0]),
    ) if isinstance(structure, dict) else []

    slides = []
    for stage_id, stage_file in ordered_items:
        stage_path = pack_dir / "files" / str(stage_file)
        slide = {
            "id": str(stage_id),
            "source": str(stage_file),
            "type": "text",
            "title": str(stage_file),
            "text": "",
            "link": "",
            "images": [],
            "questions": [],
        }

        if stage_path.suffix.lower() == ".md":
            slide["type"] = "markdown"
            slide["title"] = stage_path.stem.replace("_", " ").title()
            slide["text"] = stage_path.read_text(encoding="utf-8")
        elif stage_path.suffix.lower() == ".quiz":
            stage_data = _read_json_file(stage_path)
            slide["type"] = stage_data.get("type", "text")
            slide["title"] = stage_data.get("title", slide["title"])
            slide["text"] = stage_data.get("text", "")
            slide["link"] = stage_data.get("link", "")
            raw_images = stage_data.get("images", {})
            if isinstance(raw_images, dict):
                slide["images"] = [img for img in raw_images.values() if img]
            raw_questions = stage_data.get("questions", [])
            if isinstance(raw_questions, list):
                slide["questions"] = [
                    {
                        "id": question.get("id", f"Q{idx}"),
                        "text": question.get("text", ""),
                        "acceptable_answers": question.get("acceptable_answers", []),
                        "options": question.get("options", []),
                    }
                    for idx, question in enumerate(raw_questions, start=1)
                    if isinstance(question, dict)
                ]
        slides.append(slide)

    return {
        "pack_folder": pack_folder,
        "lesson_file": lesson_file,
        "lesson_name": lesson_data.get("name", str(lesson_file)),
        "content_pack": lesson_data.get("content_pack", str(pack_folder)),
        "stages": lesson_data.get("stages", ""),
        "slides": slides,
    }


def _designer_root(school_id, base_dir=None):
    root = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parent
    return root / "data" / "schools" / str(school_id) / "content_designer"


def _class_index_path(school_id, class_id, base_dir=None):
    return _designer_root(school_id, base_dir=base_dir) / "class_indexes" / f"{class_id}.json"


def _published_pack_dir(school_id, class_id, pack_folder, base_dir=None):
    return _designer_root(school_id, base_dir=base_dir) / "published" / str(class_id) / str(pack_folder)


def _draft_pack_dir(school_id, teacher_id, class_id, pack_folder, base_dir=None):
    return _designer_root(school_id, base_dir=base_dir) / "drafts" / str(teacher_id) / str(class_id) / str(pack_folder)


def _load_or_create_class_index(school_id, class_id, base_dir=None):
    index_path = _class_index_path(school_id, class_id, base_dir=base_dir)
    if not index_path.exists():
        return {
            "class_id": str(class_id),
            "updated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "visible_lessons": [],
        }

    try:
        index_data = _read_json_file(index_path)
    except (OSError, json.JSONDecodeError):
        return {
            "class_id": str(class_id),
            "updated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "visible_lessons": [],
        }

    if not isinstance(index_data.get("visible_lessons", []), list):
        index_data["visible_lessons"] = []

    return index_data


def _save_class_index(school_id, class_id, index_data, base_dir=None):
    index_path = _class_index_path(school_id, class_id, base_dir=base_dir)
    index_path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(index_data)
    payload["class_id"] = str(class_id)
    payload["updated_at"] = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    with open(index_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def _copy_lesson_bundle(source_pack_dir, source_lesson_file, destination_pack_dir, destination_lesson_file=None):
    source_pack_dir = Path(source_pack_dir)
    destination_pack_dir = Path(destination_pack_dir)
    destination_pack_dir.mkdir(parents=True, exist_ok=True)

    source_lesson_path = source_pack_dir / str(source_lesson_file)
    if not source_lesson_path.exists():
        raise FileNotFoundError(f"Lesson source not found: {source_lesson_path}")

    lesson_data = _read_json_file(source_lesson_path)
    dest_lesson_name = str(destination_lesson_file) if destination_lesson_file is not None else str(source_lesson_file)
    dest_lesson_path = destination_pack_dir / dest_lesson_name
    with open(dest_lesson_path, "w", encoding="utf-8") as handle:
        json.dump(lesson_data, handle, indent=2)

    source_files_dir = source_pack_dir / "files"
    destination_files_dir = destination_pack_dir / "files"
    destination_files_dir.mkdir(parents=True, exist_ok=True)

    structure = lesson_data.get("structure", {})
    if isinstance(structure, dict):
        for stage_file in structure.values():
            source_stage_path = source_files_dir / str(stage_file)
            if not source_stage_path.exists():
                continue
            target_stage_path = destination_files_dir / source_stage_path.name
            shutil.copy2(source_stage_path, target_stage_path)

    return lesson_data


def list_class_visible_lessons(school_id, class_id, base_dir=None):
    """Return lessons a class is allowed to see (published copies only)."""
    index_data = _load_or_create_class_index(school_id, class_id, base_dir=base_dir)
    visible = []
    for entry in index_data.get("visible_lessons", []):
        if not isinstance(entry, dict):
            continue
        visible.append(
            {
                "pack_folder": str(entry.get("pack_folder", "")),
                "pack_name": str(entry.get("pack_name", entry.get("pack_folder", ""))),
                "lesson_file": str(entry.get("lesson_file", "")),
                "lesson_name": str(entry.get("lesson_name", entry.get("lesson_file", ""))),
                "topic_count": int(entry.get("topic_count", 0) or 0),
                "published_by": str(entry.get("published_by", "")),
                "published_at": str(entry.get("published_at", "")),
                "class_id": str(class_id),
            }
        )
    return visible


def approve_base_lesson_for_class(school_id, class_id, teacher_id, pack_folder, lesson_file, base_dir=None):
    """Copy a base pack lesson into class published storage and index it for students."""
    base_pack_path = _base_pack_dir(base_dir=base_dir) / str(pack_folder)
    if not base_pack_path.exists():
        raise FileNotFoundError(f"Pack not found: {pack_folder}")

    destination_pack = _published_pack_dir(school_id, class_id, pack_folder, base_dir=base_dir)
    lesson_data = _copy_lesson_bundle(base_pack_path, lesson_file, destination_pack)

    lesson_name = lesson_data.get("name", str(lesson_file))
    structure = lesson_data.get("structure", {})
    topic_count = len(structure) if isinstance(structure, dict) else 0

    index_data = _load_or_create_class_index(school_id, class_id, base_dir=base_dir)
    visible = [item for item in index_data.get("visible_lessons", []) if isinstance(item, dict)]

    filtered = [
        item
        for item in visible
        if not (str(item.get("pack_folder")) == str(pack_folder) and str(item.get("lesson_file")) == str(lesson_file))
    ]

    filtered.append(
        {
            "pack_folder": str(pack_folder),
            "pack_name": str(lesson_data.get("content_pack", pack_folder)),
            "lesson_file": str(lesson_file),
            "lesson_name": str(lesson_name),
            "topic_count": topic_count,
            "published_by": str(teacher_id),
            "published_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        }
    )

    index_data["visible_lessons"] = sorted(
        filtered,
        key=lambda item: (
            str(item.get("pack_name", "")).lower(),
            str(item.get("lesson_name", "")).lower(),
        ),
    )
    _save_class_index(school_id, class_id, index_data, base_dir=base_dir)


def create_or_load_lesson_draft(school_id, class_id, teacher_id, pack_folder, lesson_file, base_dir=None):
    """Return draft lesson path, creating draft from class-published copy or base pack."""
    draft_pack = _draft_pack_dir(school_id, teacher_id, class_id, pack_folder, base_dir=base_dir)
    draft_pack.mkdir(parents=True, exist_ok=True)
    draft_lesson_path = draft_pack / str(lesson_file)

    if draft_lesson_path.exists():
        return draft_lesson_path

    published_pack = _published_pack_dir(school_id, class_id, pack_folder, base_dir=base_dir)
    if (published_pack / str(lesson_file)).exists():
        _copy_lesson_bundle(published_pack, lesson_file, draft_pack)
        return draft_lesson_path

    base_pack = _base_pack_dir(base_dir=base_dir) / str(pack_folder)
    _copy_lesson_bundle(base_pack, lesson_file, draft_pack)
    return draft_lesson_path


def load_draft_for_editing(school_id, class_id, teacher_id, pack_folder, lesson_file, base_dir=None):
    draft_lesson_path = create_or_load_lesson_draft(
        school_id,
        class_id,
        teacher_id,
        pack_folder,
        lesson_file,
        base_dir=base_dir,
    )
    draft_pack = draft_lesson_path.parent
    lesson_data = _read_json_file(draft_lesson_path)

    structure = lesson_data.get("structure", {})
    stage_files = []
    if isinstance(structure, dict):
        ordered_items = sorted(structure.items(), key=lambda item: int(item[0]) if str(item[0]).isdigit() else str(item[0]))
        for stage_id, stage_file in ordered_items:
            stage_path = draft_pack / "files" / str(stage_file)
            try:
                stage_text = stage_path.read_text(encoding="utf-8")
            except OSError:
                stage_text = ""
            stage_data = _designer_stage_data(stage_text, stage_file)
            stage_data["stage_id"] = str(stage_id)
            stage_data["file_name"] = str(stage_file)
            stage_files.append(
                stage_data
            )

    return {
        "draft_lesson_path": str(draft_lesson_path),
        "lesson_data": lesson_data,
        "stage_files": stage_files,
    }


def save_lesson_draft(
    school_id,
    class_id,
    teacher_id,
    pack_folder,
    lesson_file,
    lesson_json_text,
    stage_updates,
    image_updates=None,
    base_dir=None,
):
    draft_lesson_path = create_or_load_lesson_draft(
        school_id,
        class_id,
        teacher_id,
        pack_folder,
        lesson_file,
        base_dir=base_dir,
    )
    draft_pack = draft_lesson_path.parent
    draft_files = draft_pack / "files"
    draft_files.mkdir(parents=True, exist_ok=True)

    lesson_data = json.loads(lesson_json_text)
    if not isinstance(lesson_data, dict):
        raise ValueError("Lesson JSON must contain an object.")

    # Convert old text .json references while keeping the lesson container as JSON.
    structure = lesson_data.get("structure", {})
    if isinstance(structure, dict):
        lesson_data["structure"] = {
            str(stage_id): _designer_stage_filename(stage_file)
            for stage_id, stage_file in structure.items()
        }

    with open(draft_lesson_path, "w", encoding="utf-8") as handle:
        json.dump(lesson_data, handle, indent=2)

    if isinstance(stage_updates, dict):
        for file_name, content in stage_updates.items():
            if not file_name:
                continue
            safe_name = _designer_stage_filename(file_name)
            target = draft_files / safe_name
            stage_data = _designer_stage_data(content, safe_name)

            # Uploaded image names are placed into the stage JSON by slot.
            if isinstance(image_updates, dict):
                uploaded_images = image_updates.get(file_name, {})
                if uploaded_images:
                    images = stage_data.setdefault("images", {})
                    for slot, upload in uploaded_images.items():
                        if upload and getattr(upload, "filename", ""):
                            extension = Path(upload.filename).suffix.lower()
                            if extension not in DESIGNER_IMAGE_EXTENSIONS:
                                raise ValueError(f"Unsupported image type: {extension or 'unknown'}")
                            image_name = f"{uuid.uuid4().hex}{extension}"
                            upload.save(draft_files / image_name)
                            images[str(slot)] = image_name
                    stage_data["images"] = dict(list(images.items())[:DESIGNER_MAX_IMAGES])

            target.write_text(json.dumps(stage_data, indent=2), encoding="utf-8")

    # Remove legacy names after the canonical .quiz copies have been written.
    if isinstance(structure, dict):
        for stage_file in structure.values():
            legacy_path = draft_files / Path(str(stage_file)).name
            canonical_path = draft_files / _designer_stage_filename(stage_file)
            if legacy_path != canonical_path and legacy_path.exists():
                legacy_path.unlink()


def read_designer_form(form, lesson_data):
    """Build lesson JSON and stage JSON from the ordinary HTML form fields."""
    stage_count = int(form.get("stage_count", 0))
    stages = []
    stage_updates = {}

    for index in range(stage_count):
        file_name = form.get(f"stage_{index}_file_name") or f"designer_stage_{index + 1}.quiz"
        stage = {
            "type": form.get(f"stage_{index}_type", "text"),
            "title": form.get(f"stage_{index}_title", ""),
            "text": form.get(f"stage_{index}_text", ""),
            "images": {},
        }
        for slot in range(1, DESIGNER_MAX_IMAGES + 1):
            image_name = form.get(f"stage_{index}_image_{slot}", "")
            if image_name:
                stage["images"][str(slot)] = image_name

        if stage["type"] in {"video", "webbing"}:
            stage["link"] = form.get(f"stage_{index}_link", "")

        if stage["type"] == "quiz":
            question_count = int(form.get(f"stage_{index}_question_count", 0))
            stage["questions"] = []
            for question_index in range(question_count):
                options = []
                for key in ("A", "B", "C", "D"):
                    options.append(
                        {
                            "key": key,
                            "text": form.get(
                                f"stage_{index}_question_{question_index}_option_{key}",
                                "",
                            ),
                        }
                    )
                answer = form.get(f"stage_{index}_question_{question_index}_answer", "")
                stage["questions"].append(
                    {
                        "id": f"Q{question_index + 1}",
                        "text": form.get(
                            f"stage_{index}_question_{question_index}_text", ""
                        ),
                        "acceptable_answers": [answer] if answer else [],
                        "options": options,
                    }
                )

        stage["file_name"] = file_name
        stages.append(stage)
        stage_updates[file_name] = json.dumps(stage, indent=2)

    updated_lesson = dict(lesson_data)
    updated_lesson["name"] = form.get("lesson_name", "")
    updated_lesson["content_pack"] = form.get("content_pack", "")
    updated_lesson["stages"] = str(len(stages))
    updated_lesson["structure"] = {
        str(index + 1): stage["file_name"] for index, stage in enumerate(stages)
    }
    return updated_lesson, stages, stage_updates


def publish_draft_for_class(school_id, class_id, teacher_id, pack_folder, lesson_file, base_dir=None):
    draft_pack = _draft_pack_dir(school_id, teacher_id, class_id, pack_folder, base_dir=base_dir)
    draft_lesson = draft_pack / str(lesson_file)
    if not draft_lesson.exists():
        raise FileNotFoundError("Draft lesson not found")

    published_pack = _published_pack_dir(school_id, class_id, pack_folder, base_dir=base_dir)
    lesson_data = _copy_lesson_bundle(draft_pack, lesson_file, published_pack)

    lesson_name = lesson_data.get("name", str(lesson_file))
    structure = lesson_data.get("structure", {})
    topic_count = len(structure) if isinstance(structure, dict) else 0

    index_data = _load_or_create_class_index(school_id, class_id, base_dir=base_dir)
    visible = [item for item in index_data.get("visible_lessons", []) if isinstance(item, dict)]

    filtered = [
        item
        for item in visible
        if not (str(item.get("pack_folder")) == str(pack_folder) and str(item.get("lesson_file")) == str(lesson_file))
    ]

    filtered.append(
        {
            "pack_folder": str(pack_folder),
            "pack_name": str(lesson_data.get("content_pack", pack_folder)),
            "lesson_file": str(lesson_file),
            "lesson_name": str(lesson_name),
            "topic_count": topic_count,
            "published_by": str(teacher_id),
            "published_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        }
    )

    index_data["visible_lessons"] = sorted(
        filtered,
        key=lambda item: (
            str(item.get("pack_name", "")).lower(),
            str(item.get("lesson_name", "")).lower(),
        ),
    )
    _save_class_index(school_id, class_id, index_data, base_dir=base_dir)


def get_published_lesson_for_class(school_id, class_id, pack_folder, lesson_file, base_dir=None):
    """Load only class-published lesson content. No base fallback."""
    pack_dir = _published_pack_dir(school_id, class_id, pack_folder, base_dir=base_dir)
    lesson_path = pack_dir / str(lesson_file)
    if not lesson_path.exists():
        raise FileNotFoundError("Published lesson not found for class")

    lesson_data = _read_json_file(lesson_path)

    structure = lesson_data.get("structure", {})
    ordered_items = []
    if isinstance(structure, dict):
        ordered_items = sorted(structure.items(), key=lambda item: int(item[0]) if str(item[0]).isdigit() else str(item[0]))

    files_dir = pack_dir / "files"
    slides = []
    for stage_id, stage_file in ordered_items:
        stage_path = files_dir / str(stage_file)
        slide = {
            "id": str(stage_id),
            "source": str(stage_file),
            "type": "text",
            "title": str(stage_file),
            "text": "",
            "link": "",
            "images": [],
            "questions": [],
        }

        if stage_path.suffix.lower() == ".md":
            try:
                slide["type"] = "markdown"
                slide["title"] = stage_path.stem.replace("_", " ").title()
                slide["text"] = stage_path.read_text(encoding="utf-8")
            except OSError:
                slide["text"] = ""
            slides.append(slide)
            continue

        if stage_path.suffix.lower() == ".quiz":
            try:
                stage_data = _read_json_file(stage_path)
            except (OSError, json.JSONDecodeError):
                slides.append(slide)
                continue

            slide["type"] = stage_data.get("type", "text")
            slide["title"] = stage_data.get("title", slide["title"])
            slide["text"] = stage_data.get("text", "")
            slide["link"] = stage_data.get("link", "")

            raw_images = stage_data.get("images", {})
            if isinstance(raw_images, dict):
                slide["images"] = [img for img in raw_images.values() if img]

            raw_questions = stage_data.get("questions", [])
            if isinstance(raw_questions, list):
                normalized_questions = []
                for idx, question in enumerate(raw_questions, start=1):
                    if not isinstance(question, dict):
                        continue
                    normalized_questions.append(
                        {
                            "id": question.get("id", f"Q{idx}"),
                            "text": question.get("text", ""),
                            "acceptable_answers": question.get("acceptable_answers", []),
                        }
                    )
                slide["questions"] = normalized_questions

            slides.append(slide)

    return {
        "pack_folder": pack_folder,
        "lesson_file": lesson_file,
        "lesson_name": lesson_data.get("name", str(lesson_file)),
        "content_pack": lesson_data.get("content_pack", str(pack_folder)),
        "stages": lesson_data.get("stages", ""),
        "slides": slides,
    }


        
