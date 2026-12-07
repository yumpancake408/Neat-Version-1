import sqlite3
import json
import re
from flask import Flask, abort, flash, jsonify, render_template, redirect, request, session, url_for, send_from_directory, Response
from pathlib import Path
from threading import Lock
from threading import Thread
from datetime import *
from uuid import uuid4
import content_manager as cm
import markbook_logging as markbook
import artificial_module as ai_m

import schools_management as SCH_man


BASE_DIR = Path(__file__).resolve().parent
DB_MANAGER = SCH_man.dbmgr()
AI_ENABLE = True
if AI_ENABLE:
    ai_m.trigger_thread() #to start the AI.

SCHOOL_MANAGER_CACHE = {}
SCHOOL_MANAGER_LOCK = Lock()

with open((BASE_DIR/"serverhost.txt"), "r") as f:
    try: SERVER_HOST = f.read()
    except: SERVER_HOST = "EOE Server Host Not Provided?" #WHYYYYYYY WOULD ANYONE DO THIS? but anywaayyyy
with open((BASE_DIR/"addschpassw.txt"), "r") as f:
    try: ADD_SCH_PASSWORD = f.read()
    except: ADD_SCH_PASSWORD = "123" 

def bootstrap_database() -> None:
    lock_path = BASE_DIR / "security.lock" #The program is dependant on this file, if deleted by a malicious party the program will begin "resetting" on next run, 
    #partially corrupting data and requiring new registration. 
    #Homework and assignment data is saved still, but the software recording will fail and account data will therefore be harder to decrypt keeping it safe.
    data_dir = BASE_DIR / "data"
    school_db = data_dir / "SCH.db"
    if lock_path.exists() and lock_path.stat().st_size > 0 and school_db.exists():
       DB_MANAGER.start()
       return

    
    data_dir.mkdir(parents=True, exist_ok=True)
    if school_db.exists():
        school_db.unlink()

    DB_MANAGER.start()
    DB_MANAGER.get_current_id()
    DB_MANAGER.clean_up()
    DB_MANAGER._dbmgr__new__init__step1()


def get_school_manager(school_internal_id: int) -> SCH_man.accmgr: #func definition with type definitions to help me see real errors easier in my dev software.
    with SCHOOL_MANAGER_LOCK:
        manager = SCHOOL_MANAGER_CACHE.get(school_internal_id)       #handling manager for webpage events
        if manager is not None:
            return manager

        school_db = BASE_DIR / "data" / "SCH.db"
        with sqlite3.connect(str(school_db)) as connection: #connecting database and searching
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT school_name
                FROM SCH
                WHERE school_internal_id = ?
                """,
                (school_internal_id,),
            )
            row = cursor.fetchone()
            

        if row is None:
            raise KeyError(f"Unknown school id: {school_internal_id}") #debugging. Should never be pinged.

        manager = SCH_man.accmgr(row[0], school_internal_id)
        SCHOOL_MANAGER_CACHE[school_internal_id] = manager
        return manager 
    

    
def get_admin_email(school_internal_id):
        school_db = BASE_DIR / "data" / "SCH.db"
        with sqlite3.connect(str(school_db)) as connection: #hardcoded selecting details.
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT admin_email
                FROM SCH
                WHERE school_internal_id = ?
                """,
                (school_internal_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise KeyError(f"Unknown school id: {school_internal_id}")
        else: return row[0]

def collate_staff_data(session):
        try:
            session["account_id"]
            session["username"] 
            session["role"] 
            session['postmgr']
            session['classes']
        except: raise Exception("CALLED WITHOUT LOGIN....")
        if session['role'] != "teacher": return False
        classes = get_teacher_class_cards(session["school_id"], session["account_id"]) #grabbing page data to forward over to flask


        postmgr = cm.post_manager.from_session_data(session['postmgr'], base_dir=BASE_DIR)
        list_ = postmgr.load_posts(session['role'], session['classes'])
        posts = []
        for entry in list_:
            title = entry[0]
            content = entry[1]
            poster_id = entry[2]
            poster_tier = entry[3]
            classes_in = entry[4]
            post_id = entry[6] if len(entry) > 6 else entry[2]
            due_date = entry[7] if len(entry) > 7 else None
            post_type = entry[8] if len(entry) > 8 else ("assignment" if due_date else "post")
            created_at = entry[9] if len(entry) > 9 else None
            if created_at:
                display_time = str(created_at).replace("T", " ").replace("Z", "")
            else:
                display_time = datetime.now().strftime("%Y-%m-%d %H:%M")

            if classes_in == "all":
                class_names = ["All classes"]
            elif isinstance(classes_in, list):
                class_names = classes_in
            elif classes_in:
                class_names = [str(classes_in)]
            else:
                class_names = ["No class"]

            posts.append(
                {
                    "id": post_id,
                    "title": title,
                    "created_at": display_time,
                    "class_name": class_names[0],
                    "class_names": class_names,
                    "excerpt": content,
                    "post_type": post_type,
                    "due_date": due_date,
                }
            )

        assignment_count = sum(1 for post in posts if post.get("post_type") == "assignment")
        recent_activity = [
        ] #Add school_log_history
        return {
            "username": session["username"],
            "school_name": session["school_name"],
            "classes": classes,
            "posts": posts,
            "assignment_count": assignment_count,
            "recent_activity": recent_activity,
            "instance_hoster": SERVER_HOST
        }


def collate_student_data(session): #collecting student dashboard data for flask
        try:
            session["account_id"] #selecting sessons to make sure to catch incorrect and unauthorised session data. 
            session["username"]
            session["role"]
            session['postmgr']
            session['classes']
        except:
            raise Exception("CALLED WITHOUT LOGIN....") #In a real program, this except function would report details to the 
                                                        #the network admin and let them see if this is a security risk or not.
        if session['role'] != "student":
            return False

        class_names = session.get("classes") or []
        classes = [{"id": idx + 1, "name": class_name, "student_count": "-"} for idx, class_name in enumerate(class_names)] 
        #loads classes and formats them as dictionaries to be addressable.

        postmgr = cm.post_manager.from_session_data(session['postmgr'], base_dir=BASE_DIR)
        list_ = postmgr.load_posts(session['role'], class_names)
        posts = []
        for entry in list_:
            title = entry[0]
            content = entry[1]
            classes_in = entry[4]
            post_id = entry[6] if len(entry) > 6 else ""
            due_date = entry[7] if len(entry) > 7 else None
            post_type = entry[8] if len(entry) > 8 else ("assignment" if due_date else "post")
            created_at = entry[9] if len(entry) > 9 else None
            if created_at:
                display_time = str(created_at).replace("T", " ").replace("Z", "")
            else:
                display_time = datetime.now().strftime("%Y-%m-%d %H:%M")

            if classes_in == "all":
                visible_classes = ["All classes"]
            elif isinstance(classes_in, list):
                visible_classes = classes_in
            elif classes_in:
                visible_classes = [str(classes_in)]
            else:
                visible_classes = ["No class"]

            posts.append(
                {
                    "id": post_id,
                    "title": title,
                    "created_at": display_time,
                    "class_names": visible_classes,
                    "excerpt": content,
                    "post_type": post_type,
                    "due_date": due_date,
                }
            )

        assignment_count = sum(1 for post in posts if post.get("post_type") == "assignment")
        recent_activity = []

        return {
            "username": session["username"],
            "school_name": session["school_name"],
            "classes": classes,
            "posts": posts,
            "assignment_count": assignment_count,
            "recent_activity": recent_activity,
            "instance_hoster": SERVER_HOST,
        }


def get_school_accounts_db_path(school_id: int):
    return BASE_DIR / "data" / "schools" / str(school_id) / "Accounts.db"


DEFAULT_ACCESSIBILITY_SETTINGS = {
    "accent_primary": "#55c8be",
    "accent_secondary": "#d4a834",
    "square_corners": False,
    "dark_text": False,
    "dyslexic_style": False,
}


def accessibility_settings_path(school_id: int, account_id: int):
    return BASE_DIR / "data" / "schools" / str(school_id) / "settings" / f"{account_id}.json" #Avoids repeated mentions of this code to save file size.


def load_accessibility_settings(school_id: int, account_id: int):
    settings = dict(DEFAULT_ACCESSIBILITY_SETTINGS)
    path = accessibility_settings_path(school_id, account_id)
    try:
        with path.open("r", encoding="utf-8") as handle:               #opens the file using constants. 
            saved = json.load(handle)
        if isinstance(saved, dict):
            settings.update({key: saved[key] for key in DEFAULT_ACCESSIBILITY_SETTINGS if key in saved})
    except (OSError, json.JSONDecodeError):
        pass    #allows file handling errors to pass to avoid server shutdown.
    return settings


def save_accessibility_settings(school_id: int, account_id: int, settings):
    path = accessibility_settings_path(school_id, account_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(settings, handle, indent=2)


def get_account_class_names(school_id: int, account_id: int):
    school_accounts_db = get_school_accounts_db_path(school_id)
    if not school_accounts_db.exists():
        return []

    with sqlite3.connect(str(school_accounts_db)) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT CLS.class_name
            FROM ACCOUNT_CLASS_ROLES
            INNER JOIN CLS ON CLS.class_id = ACCOUNT_CLASS_ROLES.class_id
            WHERE ACCOUNT_CLASS_ROLES.account_id = ?
            ORDER BY CLS.class_name ASC
            """,
            (account_id,),
        )
        rows = cursor.fetchall()

    return [row[0] for row in rows]


def get_teacher_classes(school_id: int, account_id: int):
    school_accounts_db = BASE_DIR / "data" / "schools" / str(school_id) / "Accounts.db"
    if not school_accounts_db.exists():
        return []

    with sqlite3.connect(str(school_accounts_db)) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT CLS.class_id, CLS.class_name
            FROM ACCOUNT_CLASS_ROLES
            INNER JOIN CLS ON CLS.class_id = ACCOUNT_CLASS_ROLES.class_id
            WHERE ACCOUNT_CLASS_ROLES.account_id = ?
            ORDER BY CLS.class_name ASC
            """,
            (account_id,),
        )
        rows = cursor.fetchall()

    return [{"id": row[0], "name": row[1]} for row in rows]


def get_student_classes(school_id: int, account_id: int):
    school_accounts_db = get_school_accounts_db_path(school_id)
    if not school_accounts_db.exists():
        return []

    with sqlite3.connect(str(school_accounts_db)) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT CLS.class_id, CLS.class_name
            FROM ACCOUNT_CLASS_ROLES
            INNER JOIN CLS ON CLS.class_id = ACCOUNT_CLASS_ROLES.class_id
            WHERE ACCOUNT_CLASS_ROLES.account_id = ?
            ORDER BY CLS.class_name ASC
            """,
            (account_id,),
        )
        rows = cursor.fetchall()

    return [{"id": row[0], "name": row[1]} for row in rows]


def account_in_class(school_id: int, account_id: int, class_id: int):
    school_accounts_db = get_school_accounts_db_path(school_id)
    if not school_accounts_db.exists():
        return False

    with sqlite3.connect(str(school_accounts_db)) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT 1
            FROM ACCOUNT_CLASS_ROLES
            WHERE account_id = ? AND class_id = ?
            LIMIT 1
            """,
            (account_id, class_id),
        )
        return cursor.fetchone() is not None


def get_teacher_class_cards(school_id: int, account_id: int):
    class_rows = get_teacher_classes(school_id, account_id)
    school_accounts_db = get_school_accounts_db_path(school_id)   
    if not school_accounts_db.exists():
        return [] #Allows page to be viewed with data empty.

    cards = []
    with sqlite3.connect(str(school_accounts_db)) as connection:
        cursor = connection.cursor()
        for class_row in class_rows: #connects with database and grabs classes
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM ACCOUNT_CLASS_ROLES
                INNER JOIN ACC ON ACC.id = ACCOUNT_CLASS_ROLES.account_id
                WHERE ACCOUNT_CLASS_ROLES.class_id = ?
                AND ACC.teacherX_or_studentY = 1
                """,
                (class_row["id"],),
            )
            student_count = cursor.fetchone()[0]
            cards.append(
                {
                    "id": class_row["id"],
                    "name": class_row["name"],
                    "student_count": student_count,
                }
            )

    return cards


def get_students_for_school(school_id: int):
    school_accounts_db = get_school_accounts_db_path(school_id)
    if not school_accounts_db.exists():
        return []

    with sqlite3.connect(str(school_accounts_db)) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT id, username
            FROM ACC
            WHERE teacherX_or_studentY = 1
            ORDER BY username ASC
            """
        )
        rows = cursor.fetchall()

    return [{"id": row[0], "username": row[1]} for row in rows]


def get_class_member_student_ids(school_id: int, class_id: int):
    school_accounts_db = get_school_accounts_db_path(school_id)
    if not school_accounts_db.exists():
        return set()

    with sqlite3.connect(str(school_accounts_db)) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT ACCOUNT_CLASS_ROLES.account_id
            FROM ACCOUNT_CLASS_ROLES
            INNER JOIN ACC ON ACC.id = ACCOUNT_CLASS_ROLES.account_id
            WHERE ACCOUNT_CLASS_ROLES.class_id = ?
            AND ACC.teacherX_or_studentY = 1
            """,
            (class_id,),
        )
        rows = cursor.fetchall()

    return {row[0] for row in rows}


def get_students_for_classes(school_id: int, class_ids):
    school_accounts_db = get_school_accounts_db_path(school_id)
    if not school_accounts_db.exists() or not class_ids:
        return []

    placeholders = ",".join("?" for _ in class_ids)
    with sqlite3.connect(str(school_accounts_db)) as connection:
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT DISTINCT ACC.id, ACC.username
            FROM ACCOUNT_CLASS_ROLES
            INNER JOIN ACC ON ACC.id = ACCOUNT_CLASS_ROLES.account_id
            WHERE ACCOUNT_CLASS_ROLES.class_id IN ({placeholders})
            AND ACC.teacherX_or_studentY = 1
            ORDER BY ACC.username ASC
            """,
            tuple(class_ids),
        )
        rows = cursor.fetchall()

    return [{"id": row[0], "username": row[1]} for row in rows]


def teacher_manages_class(school_id: int, account_id: int, class_id: int):
    school_accounts_db = get_school_accounts_db_path(school_id)
    if not school_accounts_db.exists():
        return False

    with sqlite3.connect(str(school_accounts_db)) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT 1
            FROM ACCOUNT_CLASS_ROLES
            WHERE account_id = ?
            AND class_id = ?
            AND role = 'manager'
            LIMIT 1
            """,
            (account_id, class_id),
        )
        return cursor.fetchone() is not None


def collate_post_data(postmgr, post_id=None):
    class_options = get_teacher_classes(session["school_id"], session["account_id"]) #main function that uses prior functions to connect files together.
    classes_available = [c["name"] for c in class_options]

    base_data = {
        "username": session["username"],
        "school_name": session["school_name"],
        "post_id": "",
        "title": "",
        "post_content": "",
        "is_assignment": False,
        "due_date": "",
        "Classes_Selected": [],
        "Classes_Availible": classes_available,
        "class_options": class_options,
        "assignment_activities": [],
        "Teacher": session.get("poster_id", ""),
        "attachments": [],
        "is_edit": False,
    }

    if post_id is None:
        return base_data

    post_data = postmgr.get_post(post_id)
    selected_classes = post_data.get("classes", "all")
    if selected_classes == "all":
        selected_classes = []

    base_data.update(
        {
            "post_id": post_data.get("post_id", post_id),
            "title": post_data.get("title", ""),
            "post_content": post_data.get("content", ""),
            "is_assignment": post_data.get("post_type", "post") == "assignment",
            "due_date": post_data.get("due_date") or "",
            "post_type": post_data.get("post_type", "assignment" if post_data.get("due_date") else "post"),
            "created_at": str(post_data.get("created_at") or post_data.get("updated_at") or datetime.now().strftime("%Y-%m-%d %H:%M")).replace("T", " ").replace("Z", ""),
            "is_all_classes": post_data.get("classes", "all") == "all",
            "Classes_Selected": selected_classes,
            "Teacher": post_data.get("poster_id", session.get("poster_id", "")),
            "attachments": post_data.get("attachments", []),
            "assignment_activities": post_data.get("assignment_link") if isinstance(post_data.get("assignment_link"), list) else [],
            "is_edit": True,
        }
    )
    return base_data


def build_post_attachment_context(postmgr, post_data):
    attachments = []
    post_id = post_data.get("post_id")
    school_id = session.get("school_id")
    for attachment in post_data.get("attachments", []):
        if not isinstance(attachment, dict):
            continue

        relative_path = attachment.get("relative_path") or ""
        file_name = attachment.get("original_name") or attachment.get("stored_name") or Path(relative_path).name
        if post_id and relative_path and school_id is not None:
            file_url = url_for("download_post_attachment", school_id=school_id, post_id=post_id, filename=Path(relative_path).name)
        else:
            file_url = None

        attachments.append(
            {
                "name": file_name,
                "size": attachment.get("size"),
                "mime_type": attachment.get("mime_type"),
                "url": file_url,
            }
        )

    return attachments

def create_app() -> Flask:
    bootstrap_database()
    

    app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "interface" / "templates"),
    static_folder=str(BASE_DIR / "interface"),
    )
    app.secret_key = "remi-development-secret-key"
    print("BASE_DIR:", BASE_DIR)
    print("Static folder:", app.static_folder)
    print("Static URL path:", app.static_url_path)
    print("URL map:", app.url_map)


    @app.get("/health")
    def health() -> tuple[dict[str, str], int]: #general testing code. 
        print("BASE_DIR:", BASE_DIR)
        print(
    "Font exists:",
    (BASE_DIR / "interface" / "font" / "OpenDyslexic-Regular.otf").exists()
)
        return {"status": "up and running"}, 200
    

    @app.get("/schools/<int:school_internal_id>")
    def school_info(school_internal_id: int):
        try:
            manager = get_school_manager(school_internal_id)
            school_name = manager.name
            school_id = school_internal_id
            instance_hoster = SERVER_HOST
            network_admin_email = get_admin_email(school_internal_id)
        except KeyError:
            abort(404)
        return render_template("school_login.html", methods="POST", school_name=school_name, school_id=school_id, instance_hoster=SERVER_HOST, network_admin_email=network_admin_email)
        #return jsonify(
        #  {
        #      "school_id": manager.sch,
        #      "school_name": manager.name,
        #      "accounts_database": str(manager.instance),
        #  }
        #) #Debugging code to checkinstance and manager data to help diagnose security vulnerabilities. (Privellage escalation were possible before this by modifying client sessions.) 
    
    
    @app.get("/")
    @app.get("/pick-school")
    def root_school_picker():
        
        school_db = BASE_DIR/"data"/"SCH.db"
        schools = []
        try:
            if school_db.exists():
                with sqlite3.connect(str(school_db)) as conn:
                    cur = conn.cursor()
                    cur.execute("SELECT school_internal_id, school_name FROM SCH WHERE registered_currently=1")
                    schools = cur.fetchall()
                return render_template("school_picker.html", schools=schools, instance_hoster=SERVER_HOST)
        except Exception as e:
            return {"Hello!":" Please contact your Hosting Admin. The server is experiencing a problem",
                    "Below":"There is information below to be viewed by a system moderator.",
                    "error":"NEAt is not setup with a school right now.... ", 
                    "other_causes":"Someone may have tampered with security.lock. Please go offline and perform data maintenance and relink data.",
                    "technical error":f"A error occured within the Root_school_picker function: {e}"
                    }
    @app.post("/login")
    def login():
        school_id = int(request.form["school_id"])
        username = request.form["username"]
        password = request.form["password"]

        try:
            manager = get_school_manager(school_id)
        except KeyError:
            abort(404)

        account = manager.authenticate(username, password, school_id)
        if account is None:
            flash("Invalid username or password", "error")
            return redirect(url_for("school_info", school_internal_id=school_id))

        session.clear()
        session["school_id"] = school_id
        session['postmgr'] = cm.post_manager(school_id, manager.name, username, account['role']).to_session_data()
        session["school_name"] = manager.name
        session["account_id"] = account["id"]
        session["username"] = account["username"]
        session["role"] = account["role"]
        session['classes'] = get_account_class_names(school_id, account["id"])
        session["poster_id"] = manager.fetch("Unique_poster_id", "ACC", f"id = {account['id']}")
        return redirect(url_for("dashboard"))
        
    @app.get("/dashboard")
    def dashboard():  #dashboard switching per user to avoid data manipulation and hard path url usage to escalate privellages.
        if "account_id" not in session:
            return redirect(url_for("root_school_picker"))
        if session["role"] == "teacher":
            context = collate_staff_data(session)
            return render_template("staff_dashboard.html", **context)
        else:
            context = collate_student_data(session)
            return render_template("student_dashboard.html", **context)

    @app.get("/accessibility.css")
    def accessibility_css():  #Settings Page code to allow accessibility options to comply with responsive accesible design
        if session.get("role") not in ["student","teacher"]:
            return Response("", mimetype="text/css")
        
        settings = load_accessibility_settings(session["school_id"], session["account_id"])
        primary = settings["accent_primary"]
        secondary = settings["accent_secondary"]
        text = "#000000" if settings["dark_text"] else "var(--text)"
        dyslexic = '"OpenDyslexic", Tahoma, sans-serif' if settings["dyslexic_style"] else "inherit"
        letter_spacing = "0.04em" if settings["dyslexic_style"] else "normal"
        radius_css = "--radius-xl: 0px; --radius-lg: 0px; --radius-md: 0px; --radius-sm: 0px;" if settings["square_corners"] else ""
        css = (
            """@font-face {
                    font-family: "OpenDyslexic";
                    src: url("/interface/font/OpenDyslexic-Regular.otf") format("opentype");
                    font-weight: 400;
                    font-style: normal;
                        }

                @font-face {
                    font-family: "OpenDyslexic";
                    src: url("/interface/font/OpenDyslexic-Bold.otf") format("opentype");
                    font-weight: 700;
                    font-style: normal;
                        }

                @font-face {
                    font-family: "OpenDyslexic";
                    src: url("/interface/font/OpenDyslexic-Italic.otf") format("opentype");
                    font-weight: 400;
                    font-style: italic;
                        }

                @font-face {
                    font-family: "OpenDyslexic";
                    src: url("/interface/font/OpenDyslexic-Bold-Italic.otf") format("opentype");
                    font-weight: 700;
                    font-style: italic;
                            }
                            """
            ":root {"
            f"--brand: {primary}; --brand-dark: {primary}; --brand-soft: color-mix(in srgb, {primary} 14%, transparent);"
            f"--accent: {secondary}; --accent-dark: {secondary}; --accent-soft: color-mix(in srgb, {secondary} 16%, transparent);"
            f"--text: {text}; {radius_css}"
            "}"
            f"body {{ font-family: {dyslexic}; letter-spacing: {letter_spacing}; line-height: {'1.7' if settings['dyslexic_style'] else 'normal'}; }}"
            "body.dashboard-page .card, body.dashboard-page .dashboard-topbar { border-radius: var(--radius-md); }"
        )
        return Response(css, mimetype="text/css")
    @app.get("/logout")
    def logout():
        session.clear()
        return redirect(url_for("root_school_picker"))
    @app.get("/class_view")
    def class_view():
        if session.get('role') != "teacher":
            abort(403)

        classes = get_teacher_class_cards(session["school_id"], session["account_id"])
        selected_class_id = request.args.get("class_id", type=int)
        class_ids = {entry["id"] for entry in classes}

        if classes and (selected_class_id is None or selected_class_id not in class_ids):
            selected_class_id = classes[0]["id"]

        selected_class_name = None
        for class_entry in classes:
            if class_entry["id"] == selected_class_id:
                selected_class_name = class_entry["name"]
                break

        students = get_students_for_school(session["school_id"])
        selected_members = set()
        if selected_class_id is not None:
            selected_members = get_class_member_student_ids(session["school_id"], selected_class_id)

        return render_template(
            "class_view.html",
            username=session["username"],
            school_name=session["school_name"],
            instance_hoster=SERVER_HOST,
            classes=classes,
            selected_class_id=selected_class_id,
            selected_class_name=selected_class_name,
            students=students,
            selected_members=selected_members,
        )

    @app.get("/revision")
    def revision():
        if session.get("role") != "student":
            abort(403)

        classes = get_student_classes(session["school_id"], session["account_id"])
        class_ids = [entry["id"] for entry in classes]

        lessons_by_class = []
        for class_entry in classes:
            visible_lessons = cm.list_class_visible_lessons(
                session["school_id"],
                class_entry["id"],
                base_dir=BASE_DIR,
            )
            lessons_by_class.append(
                {
                    "class_id": class_entry["id"],
                    "class_name": class_entry["name"],
                    "lessons": visible_lessons,
                }
            )

        total_lessons = sum(len(entry["lessons"]) for entry in lessons_by_class)

        return render_template(
            "revise.html",
            username=session.get("username"),
            school_name=session.get("school_name"),
            instance_hoster=SERVER_HOST,
            class_ids=class_ids,
            lessons_by_class=lessons_by_class,
            total_lessons=total_lessons,
        )

    @app.get("/content_manager")
    def teacher_content_manager():
        if session.get("role") != "teacher":
            abort(403)

        lessons = cm.list_base_pack_lessons(base_dir=BASE_DIR)
        return render_template(
            "content_manager.html",
            username=session.get("username"),
            school_name=session.get("school_name"),
            instance_hoster=SERVER_HOST,
            lessons=lessons,
        )

    @app.get("/designer")
    def lesson_designer_index():
        if session.get("role") != "teacher":
            abort(403)

        classes = get_teacher_classes(session["school_id"], session["account_id"])
        if not classes:
            return render_template(
                "designer_index.html",
                username=session.get("username"),
                school_name=session.get("school_name"),
                instance_hoster=SERVER_HOST,
                classes=[],
                selected_class=None,
                approved_lessons=[],
                base_lessons=[],
            )

        selected_class_id = request.args.get("class_id", type=int)
        valid_ids = {entry["id"] for entry in classes}
        if selected_class_id is None or selected_class_id not in valid_ids:
            selected_class_id = classes[0]["id"]

        selected_class = next((entry for entry in classes if entry["id"] == selected_class_id), classes[0])

        approved_lessons = cm.list_class_visible_lessons(
            session["school_id"],
            selected_class_id,
            base_dir=BASE_DIR,
        )
        base_lessons = cm.list_base_pack_lessons(base_dir=BASE_DIR)

        return render_template(
            "designer_index.html",
            username=session.get("username"),
            school_name=session.get("school_name"),
            instance_hoster=SERVER_HOST,
            classes=classes,
            selected_class=selected_class,
            approved_lessons=approved_lessons,
            base_lessons=base_lessons,
        )

    @app.post("/designer/approve")
    def designer_approve_base():
        if session.get("role") != "teacher":
            abort(403)

        class_id = request.form.get("class_id", type=int)
        pack_folder = (request.form.get("pack_folder") or "").strip()
        lesson_file = (request.form.get("lesson_file") or "").strip()

        if class_id is None or not pack_folder or not lesson_file:
            flash("Missing class or lesson selection.", "error")
            return redirect(url_for("lesson_designer_index"))

        if not teacher_manages_class(session["school_id"], session["account_id"], class_id):
            abort(403)

        try:
            cm.approve_base_lesson_for_class(
                session["school_id"],
                class_id,
                session.get("account_id"),
                pack_folder,
                lesson_file,
                base_dir=BASE_DIR,
            )
            flash("Lesson approved for class and copied to school storage.", "success")
        except FileNotFoundError:
            flash("Could not find selected lesson in base packs.", "error")

        return redirect(url_for("lesson_designer_index", class_id=class_id))

    @app.get("/designer/edit/<int:class_id>/<pack_folder>/<lesson_file>")
    def designer_edit_lesson(class_id: int, pack_folder: str, lesson_file: str):
        if session.get("role") != "teacher":
            abort(403)

        if not teacher_manages_class(session["school_id"], session["account_id"], class_id):
            abort(403)

        try:
            draft_data = cm.load_draft_for_editing(
                session["school_id"],
                class_id,
                session["account_id"],
                pack_folder,
                lesson_file,
                base_dir=BASE_DIR,
            )
        except FileNotFoundError:
            abort(404)

        return render_template(
            "designer_editor.html",
            username=session.get("username"),
            school_name=session.get("school_name"),
            instance_hoster=SERVER_HOST,
            class_id=class_id,
            pack_folder=pack_folder,
            lesson_file=lesson_file,
            lesson_data=draft_data["lesson_data"],
            lesson_json=json.dumps(draft_data["lesson_data"], indent=2),
            stages=draft_data["stage_files"],
        )

    @app.post("/designer/save")
    def designer_save_draft():
        if session.get("role") != "teacher":
            abort(403)

        class_id = request.form.get("class_id", type=int)
        pack_folder = (request.form.get("pack_folder") or "").strip()
        lesson_file = (request.form.get("lesson_file") or "").strip()
        if class_id is None or not pack_folder or not lesson_file:
            flash("Missing class or lesson metadata.", "error")
            return redirect(url_for("lesson_designer_index"))

        if not teacher_manages_class(session["school_id"], session["account_id"], class_id):
            abort(403)

        draft_path = cm.create_or_load_lesson_draft(
            session["school_id"],
            class_id,
            session["account_id"],
            pack_folder,
            lesson_file,
            base_dir=BASE_DIR,
        )
        lesson_data = cm._read_json_file(draft_path)
        lesson_data, stages, stage_updates = cm.read_designer_form(request.form, lesson_data)
        submitted_order = [
        file_name
        for file_name in request.form.get("stage_order", "").split(",")
        if file_name
        ]

        stages_by_filename = {
        stage["file_name"]: stage
        for stage in stages
        }

        ordered_stages = []

        for file_name in submitted_order:
            if file_name in stages_by_filename:
                ordered_stages.append(stages_by_filename[file_name])

        stages = ordered_stages
        action_value = request.form.get("action", "save")
        action_parts = action_value.split(":")
        action = action_parts[0]
        action_index = int(action_parts[1]) if len(action_parts) == 2 else None
        question_index = int(action_parts[2]) if len(action_parts) == 3 else None
        if action == "add_text":
            stages.append({"type": "text", "title": "", "text": "", "images": {}, "file_name": ""})
        elif action == "add_video":
            stages.append({"type": "video", "title": "", "text": "", "link": "", "images": {}, "file_name": ""})
        elif action == "add_web":
            stages.append({"type": "webbing", "title": "", "text": "", "link": "", "images": {}, "file_name": ""})
        elif action == "add_quiz":
            stages.append({"type": "quiz", "title": "", "text": "", "questions": [], "images": {}, "file_name": ""})
        elif action == "remove" and action_index is not None:
            stages.pop(action_index)
        elif action == "up" and action_index is not None and action_index > 0:
            stages[action_index - 1], stages[action_index] = stages[action_index], stages[action_index - 1]
        elif action == "down" and action_index is not None and action_index < len(stages) - 1:
            stages[action_index], stages[action_index + 1] = stages[action_index + 1], stages[action_index]
        elif action == "add_question" and action_index is not None:
            stages[action_index].setdefault("questions", []).append(
                {
                    "id": f"Q{len(stages[action_index].get('questions', [])) + 1}",
                    "text": "",
                    "acceptable_answers": [],
                    "options": [
                        {"key": "A", "text": ""},
                        {"key": "B", "text": ""},
                        {"key": "C", "text": ""},
                        {"key": "D", "text": ""},
                    ],
                }
            )
        elif (
            action == "remove_question"
            and action_index is not None
            and question_index is not None
        ):
            stages[action_index].get("questions", []).pop(question_index)

        stage_updates = {}
        structure = {}
        for index, stage in enumerate(stages):
            file_name = stage.get("file_name") or f"designer_stage_{index + 1}.quiz"
            stage["file_name"] = file_name
            structure[str(index + 1)] = file_name
            stage_copy = dict(stage)
            stage_copy.pop("file_name", None)
            stage_updates[file_name] = json.dumps(stage_copy, indent=2)
        lesson_data["structure"] = structure
        lesson_data["stages"] = str(len(stages))

        image_updates = {}
        for key in request.files.keys():
            if not key.startswith("stage_image__"):
                continue
            _, file_name, slot = key.split("__", 2)
            image_updates.setdefault(file_name, {})[slot] = request.files[key]

        try:
            cm.save_lesson_draft(
                session["school_id"],
                class_id,
                session["account_id"],
                pack_folder,
                lesson_file,
                json.dumps(lesson_data),
                stage_updates,
                image_updates=image_updates,
                base_dir=BASE_DIR,
            )
            flash("Draft saved.", "success")
        except (json.JSONDecodeError, ValueError) as error:
            flash(f"Lesson could not be saved: {error}", "error")

        return redirect(url_for("designer_edit_lesson", class_id=class_id, pack_folder=pack_folder, lesson_file=lesson_file))

    @app.post("/designer/publish")
    def designer_publish_draft():
        if session.get("role") != "teacher":
            abort(403)

        class_id = request.form.get("class_id", type=int)
        pack_folder = (request.form.get("pack_folder") or "").strip()
        lesson_file = (request.form.get("lesson_file") or "").strip()

        if class_id is None or not pack_folder or not lesson_file:
            flash("Missing class or lesson metadata.", "error")
            return redirect(url_for("lesson_designer_index"))

        if not teacher_manages_class(session["school_id"], session["account_id"], class_id):
            abort(403)

        try:
            cm.publish_draft_for_class(
                session["school_id"],
                class_id,
                session["account_id"],
                pack_folder,
                lesson_file,
                base_dir=BASE_DIR,
            )
            flash("Draft published for class.", "success")
        except FileNotFoundError:
            flash("Draft not found. Save a draft before publishing.", "error")

        return redirect(url_for("lesson_designer_index", class_id=class_id))

    @app.get("/lesson_view/<pack_folder>/<lesson_file>")
    def lesson_view(pack_folder: str, lesson_file: str):
        if "account_id" not in session:
            return redirect(url_for("root_school_picker"))

        try:
            if session.get("role") == "student":
                class_id = request.args.get("class_id", type=int)
                if class_id is None:
                    abort(403)
                if not account_in_class(session["school_id"], session["account_id"], class_id):
                    abort(403)
                lesson = cm.get_published_lesson_for_class(
                    session["school_id"],
                    class_id,
                    pack_folder,
                    lesson_file,
                    base_dir=BASE_DIR,
                )
            elif request.args.get("draft") == "1" and session.get("role") == "teacher":
                class_id = request.args.get("class_id", type=int)
                if class_id is None or not teacher_manages_class(session["school_id"], session["account_id"], class_id):
                    abort(403)
                lesson = cm.get_draft_lesson_for_teacher(
                    session["school_id"],
                    class_id,
                    session["account_id"],
                    pack_folder,
                    lesson_file,
                    base_dir=BASE_DIR,
                )
            else:
                lesson = cm.get_base_pack_lesson(pack_folder, lesson_file, base_dir=BASE_DIR)
        except FileNotFoundError:
            abort(404)
        except json.JSONDecodeError:
            abort(500)

        return render_template(
            "lesson_view.html",
            username=session.get("username"),
            school_name=session.get("school_name"),
            instance_hoster=SERVER_HOST,
            lesson=lesson,
        )

    @app.get("/approved-lessons/<int:class_id>")
    def approved_lessons_for_assignment(class_id: int):
        if session.get("role") != "teacher" or not teacher_manages_class(session["school_id"], session["account_id"], class_id):
            abort(403)
        return jsonify(cm.list_class_visible_lessons(session["school_id"], class_id, base_dir=BASE_DIR))

    @app.get("/view_post/<post_id>")
    def view_post(post_id: str):
        if session.get('role') == "teacher":
            abort(403)
        postmgr = cm.post_manager.from_session_data(session['postmgr'], base_dir=BASE_DIR)
        try:
            context = collate_post_data(postmgr, post_id)
        except FileNotFoundError:
            abort(404)
        post_data = postmgr.get_post(post_id)
        if session.get("role") == "student":
            markbook.record_event(
                {
                    "school_id": session["school_id"],
                    "student_id": session["account_id"],
                    "event_type": "post_opened",
                    "post_id": post_id,
                    "assignment_activities": post_data.get("assignment_link", []),
                },
                base_dir=BASE_DIR,
            )
        context["post_content"] = post_data.get("content", "")
        context["post_type"] = post_data.get("post_type", "assignment" if post_data.get("due_date") else "post")
        context["due_date"] = post_data.get("due_date") or ""
        context["attachments"] = build_post_attachment_context(postmgr, post_data)
        context["assignment_activities"] = post_data.get("assignment_link") if isinstance(post_data.get("assignment_link"), list) else []
        context["post_id"] = post_id
        return render_template("post_view_student.html", **context)

    @app.post("/markbook/activity-event")
    def markbook_activity_event():
        if session.get("role") != "student":
            abort(403)

        event = request.get_json(silent=True) or {}
        post_id = str(event.get("post_id", ""))
        postmgr = cm.post_manager.from_session_data(session["postmgr"], base_dir=BASE_DIR)
        try:
            post_data = postmgr.get_post(post_id)
        except FileNotFoundError:
            abort(404)

        activity = event.get("activity") or {}
        assignment_activities = post_data.get("assignment_link") if isinstance(post_data.get("assignment_link"), list) else []
        match = next(
            (
                item for item in assignment_activities
                if item.get("pack_folder") == activity.get("pack_folder")
                and item.get("lesson_file") == activity.get("lesson_file")
            ),
            None,
        )
        if match is None or not account_in_class(session["school_id"], session["account_id"], int(match["class_id"])):
            abort(403)

        event.update(
            {
                "school_id": session["school_id"],
                "student_id": session["account_id"],
                "post_id": post_id,
                "class_id": int(match["class_id"]),
                "activity": match,
            }
        )
        try:
            markbook.record_event(event, base_dir=BASE_DIR)
        except ValueError:
            abort(400)
        return {"status": "recorded"}, 201

    @app.get("/post-files/<int:school_id>/<post_id>/<path:filename>")
    def download_post_attachment(school_id: int, post_id: str, filename: str):
        if session.get("account_id") is None or session.get("school_id") != school_id:
            abort(403)

        postmgr = cm.post_manager.from_session_data(session["postmgr"], base_dir=BASE_DIR)
        post_data = postmgr.get_post(post_id)
        attachments = post_data.get("attachments", [])
        attachment_match = None
        for attachment in attachments:
            if not isinstance(attachment, dict):
                continue
            if Path(attachment.get("stored_name", "")).name == filename:
                attachment_match = attachment
                break

        if attachment_match is None:
            abort(404)

        file_path = postmgr.files_dir / "posts" / post_id
        return send_from_directory(file_path, filename, as_attachment=True, download_name=attachment_match.get("original_name", filename))

    @app.get("/create_class")
    def create_class():
        return redirect(url_for("class_view"))

    @app.post("/create_class")
    def create_class_post():
        if session.get('role') != "teacher":
            abort(403)

        class_name = request.form.get("class_name", "").strip()
        if not class_name:
            flash("Class name cannot be empty.", "error")
            return redirect(url_for("class_view"))

        school_accounts_db = get_school_accounts_db_path(session["school_id"])
        with sqlite3.connect(str(school_accounts_db)) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute("INSERT INTO CLS(class_name) VALUES (?)", (class_name,))
                class_id = cursor.lastrowid
            except sqlite3.IntegrityError:
                cursor.execute("SELECT class_id FROM CLS WHERE class_name = ?", (class_name,))
                row = cursor.fetchone()
                class_id = row[0] if row else None
                flash("Class already exists. Opened existing class.", "error")
            if class_id is not None:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO ACCOUNT_CLASS_ROLES(account_id, class_id, role)
                    VALUES(?, ?, 'manager')
                    """,
                    (session["account_id"], class_id),
                )
            connection.commit()

        if class_id is None:
            return redirect(url_for("class_view"))

        flash("Class created successfully.", "success")
        return redirect(url_for("class_view", class_id=class_id))

    @app.post("/class_view/<int:class_id>/members")
    def update_class_members(class_id: int):
        if session.get('role') != "teacher":
            abort(403)

        if not teacher_manages_class(session["school_id"], session["account_id"], class_id):
            abort(403)

        selected_student_ids_raw = request.form.getlist("student_ids")
        selected_student_ids = set()
        for student_id in selected_student_ids_raw:
            try:
                selected_student_ids.add(int(student_id))
            except ValueError:
                continue

        school_accounts_db = get_school_accounts_db_path(session["school_id"])
        with sqlite3.connect(str(school_accounts_db)) as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                DELETE FROM ACCOUNT_CLASS_ROLES
                WHERE class_id = ?
                AND account_id IN (
                    SELECT id FROM ACC WHERE teacherX_or_studentY = 1
                )
                """,
                (class_id,),
            )
            for student_id in selected_student_ids:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO ACCOUNT_CLASS_ROLES(account_id, class_id, role)
                    VALUES(?, ?, 'member')
                    """,
                    (student_id, class_id),
                )
            connection.commit()

        flash("Class membership updated.", "success")
        return redirect(url_for("class_view", class_id=class_id))
    @app.get("/new_post")
    def new_post():
        if session.get('role') != "teacher":
            abort(403)
        postmgr = cm.post_manager.from_session_data(session['postmgr'], base_dir=BASE_DIR)
        context = collate_post_data(postmgr)
        return render_template("post_editor.html", **context)

    @app.get("/edit_post/<post_id>")
    def edit_post(post_id: str):
        if session.get('role') != "teacher":
            abort(403)
        postmgr = cm.post_manager.from_session_data(session['postmgr'], base_dir=BASE_DIR)
        try:
            context = collate_post_data(postmgr, post_id)
        except FileNotFoundError:
            abort(404)
        return render_template("post_editor.html", **context)

    @app.post("/save_post")
    def save_post():
        if session.get('role') != "teacher":
            abort(403)

        postmgr = cm.post_manager.from_session_data(session['postmgr'], base_dir=BASE_DIR)
        post_id = request.form.get("post_id", "").strip()
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        selected_classes = request.form.getlist("classes")
        post_scope = request.form.get("post_scope", "classes")
        is_assignment = request.form.get("is_assignment") == "on"
        due_date = request.form.get("due_date", "").strip()
        assignment_activities = []
        try:
            raw_assignment_activities = json.loads(request.form.get("assignment_activities", "[]"))
            if isinstance(raw_assignment_activities, list):
                assignment_activities = [item for item in raw_assignment_activities if isinstance(item, dict)]
        except json.JSONDecodeError:
            flash("The linked revision tasks could not be read.", "error")

        if not is_assignment:
            due_date = None

        post_type = "assignment" if is_assignment else "post"

        if not title:
            flash("Please add a title before saving.", "error")
            form_context = collate_post_data(postmgr, post_id) if post_id else collate_post_data(postmgr)
            form_context["title"] = title
            form_context["post_content"] = content
            form_context["Classes_Selected"] = selected_classes
            form_context["is_assignment"] = is_assignment
            form_context["due_date"] = due_date or ""
            return render_template("post_editor.html", **form_context)

        if not content:
            flash("Please add content before saving.", "error")
            form_context = collate_post_data(postmgr, post_id) if post_id else collate_post_data(postmgr)
            form_context["title"] = title
            form_context["post_content"] = content
            form_context["Classes_Selected"] = selected_classes
            form_context["is_assignment"] = is_assignment
            form_context["due_date"] = due_date or ""
            return render_template("post_editor.html", **form_context)

        if is_assignment and not due_date:
            flash("Assignments require a due date.", "error")
            form_context = collate_post_data(postmgr, post_id) if post_id else collate_post_data(postmgr)
            form_context["title"] = title
            form_context["post_content"] = content
            form_context["Classes_Selected"] = selected_classes
            form_context["is_assignment"] = is_assignment
            form_context["due_date"] = ""
            return render_template("post_editor.html", **form_context)

        if post_scope == "all":
            class_payload = "all"
        else:
            class_payload = selected_classes

        if is_assignment:
            teacher_classes_by_id = {
                str(item["id"]): item["name"]
                for item in get_teacher_classes(session["school_id"], session["account_id"])
            }
            target_class_names = set(class_payload) if class_payload != "all" else set(teacher_classes_by_id.values())
            validated_activities = []
            for activity in assignment_activities:
                class_id = str(activity.get("class_id", ""))
                if class_id not in teacher_classes_by_id or teacher_classes_by_id[class_id] not in target_class_names:
                    abort(400, description="Assignment task class is not one of the selected post classes.")

                approved_lessons = cm.list_class_visible_lessons(
                    session["school_id"], int(class_id), base_dir=BASE_DIR
                )
                approved_match = next(
                    (
                        lesson for lesson in approved_lessons
                        if lesson["pack_folder"] == str(activity.get("pack_folder", ""))
                        and lesson["lesson_file"] == str(activity.get("lesson_file", ""))
                    ),
                    None,
                )
                if approved_match is None:
                    abort(400, description="Assignment task must be an approved lesson for its class.")
                validated_activities.append(
                    {
                        "class_id": int(class_id),
                        "pack_folder": approved_match["pack_folder"],
                        "lesson_file": approved_match["lesson_file"],
                        "lesson_name": approved_match["lesson_name"],
                    }
                )
            assignment_activities = validated_activities

        existing_attachments = []
        if post_id:
            try:
                existing_data = postmgr.get_post(post_id)
                existing_attachments = existing_data.get("attachments", [])
            except FileNotFoundError:
                flash("Post not found. Saving as a new post instead.", "error")
                post_id = ""

        if not post_id:
            post_id = uuid4().hex

        uploads = request.files.getlist("attachments")
        new_attachments = postmgr.store_attachments(post_id, uploads)
        all_attachments = existing_attachments + new_attachments

        postmgr.save_post(
            post_id=post_id,
            title=title,
            content=content,
            unique_poster_id=session.get("poster_id", ""),
            account_tier=session.get("role", "teacher"),
            classes=class_payload,
            attachments=all_attachments,
            post_type=post_type,
            due_date=due_date,
            assignment=assignment_activities if is_assignment else [],
        )

        flash("Post saved successfully.", "success")
        return redirect(url_for("dashboard"))
    @app.get("/delete/<post_id>")
    def delete_post(post_id: str):
        if session.get('role') != "teacher":
            abort(403)

        postmgr = cm.post_manager.from_session_data(session['postmgr'], base_dir=BASE_DIR)
        try:
            postmgr.delete_post(post_id)
        except FileNotFoundError:
            abort(404)

        return redirect(url_for("dashboard"))

    @app.get("/new_assignment")
    def new_assignment():
        return redirect(url_for("root_school_picker"))
    @app.get("/marking_assignment")
    def grade_assignment():
        return redirect(url_for("root_school_picker"))
    @app.get("/student-list")
    def student_list():
        return redirect(url_for("class_view"))
    @app.get("/messages")
    def messages():
        return redirect(url_for("root_school_picker"))
    @app.get("/settings")
    def settings():
        if session.get("role") not in ["student", "teacher"]:
            abort(403)
        return render_template(
            "settings.html",
            school_name=session["school_name"],
            username=session["username"],
            settings=load_accessibility_settings(session["school_id"], session["account_id"]),
        )

    @app.post("/settings/accessibility")
    def save_settings():
        if session.get("role") not in ['student', 'teacher']:
            abort(403)

        hex_pattern = re.compile(r"^#[0-9a-fA-F]{6}$")
        primary = request.form.get("accent_primary", "").strip()
        secondary = request.form.get("accent_secondary", "").strip()
        if not hex_pattern.fullmatch(primary) or not hex_pattern.fullmatch(secondary):
            flash("Accent colours must be six-digit hexadecimal colours.", "error")
            return redirect(url_for("settings"))

        save_accessibility_settings(
            session["school_id"],
            session["account_id"],
            {
                "accent_primary": primary,
                "accent_secondary": secondary,
                "square_corners": request.form.get("square_corners") == "on",
                "dark_text": request.form.get("dark_text") == "on",
                "dyslexic_style": request.form.get("dyslexic_style") == "on",
            },
        )
        flash("Accessibility settings saved.", "success")
        return redirect(url_for("settings"))
    @app.get("/markbook_page")
    def markbook_page():
        if session.get("role") not in ['teacher']:
            abort(403)

        class_options = get_teacher_classes(session["school_id"], session["account_id"])
        students = get_students_for_classes(
            session["school_id"],
            [class_item["id"] for class_item in class_options],
        )
        markbook_rows, lessons = markbook.collect_markbook_rows(
            session["school_id"],
            class_options,
            students,
            base_dir=BASE_DIR,
        )
        return render_template(
            "markbook.html",
            school_name=session["school_name"],
            instance_hoster=SERVER_HOST,
            class_options=class_options,
            lessons=lessons,
            markbook_rows=markbook_rows,
        )
        
        

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True, debug=True)
