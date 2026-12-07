import sqlite3, os, pickle
from cryptography import *
from pathlib import Path
import sys, time

PROJECT_ROOT = Path(__file__).resolve().parent
path = str(PROJECT_ROOT)
LOCK_PATH = PROJECT_ROOT / "security.lock"
if __name__ =="__main__":
    print("This is a module, not a main program. This must be imported not used directly.")#

class Inherit_Utilities:
    def hash_(self, de_orno, value, file):
        from cryptography.fernet import Fernet
        payload = value if isinstance(value, bytes) else value.encode('utf-8')
        if de_orno:
            with open(file, "rb") as f:
                cipher = Fernet(pickle.load(f))
                return cipher.decrypt(payload)
        if not de_orno:
            with open(file, "rb") as f:
                cipher = Fernet(pickle.load(f))
                return cipher.encrypt(payload)
class dbmgr(Inherit_Utilities):
    def __init__(self):
        #holds properties....
        self.HEURISTIC_ID_METHOD = True
    def get_sch_id(self, school_name):
        sql = f"SELECT school_internal_id FROM SCH WHERE school_name = '{school_name}'"
        self.manage.execute(sql)
        return self.manage.fetchone()
    def get_staff_key(self, school_name):
        sql = f"SELECT secure_add_staff_key FROM SCH WHERE school_name = '{school_name}'"
        self.manage.execute(sql)
        return self.manage.fetchone()
    def get_student_key(self, school_name):
        sql = f"SELECT add_student_key FROM SCH WHERE school_name = '{school_name}'"
        self.manage.execute(sql)
        return self.manage.fetchone()
    def get_current_id(self):
        try:
            if not LOCK_PATH.exists() or LOCK_PATH.stat().st_size == 0:
                with open(LOCK_PATH, "wb") as f:
                    pickle.dump(0, f)
                return 0
            with open(LOCK_PATH, "rb") as f:
                return pickle.load(f)
        except (EOFError, pickle.UnpicklingError):
            with open(LOCK_PATH, "wb") as f:
                pickle.dump(0, f)
            return 0
    def increment_id(self):
        current_id = int(self.get_current_id())
        with open(LOCK_PATH, "wb") as f:
            pickle.dump(current_id + 1, f)
    def __new__init__step1(self):
        print("Registering program for the first time. Please double check /data/schools is empty."\
              "/data/schools having content may lead to corruption if prior corrupted school data is here and overlaps with new school directories. "\
                "A better solution to avoid this problem is extract content you want into the school. Adding content packs etc.")
        input("\n\nThe program is waiting for an enter....\n\n>>> ")
        print("Starting Remi NewServer Setup.... ")
        print("Beginning Stage 1")
        with open(LOCK_PATH, "wb") as f:
            pickle.dump(0, f)
        self.start()
        self.clean_up()
        time.sleep(5) #Adds a little wait to give everything time to write and to make setup feel streamlined and less overwhelming.
        print("Stage 1 Finished")
        print("Jumping to Step 2 -- Managed by UI") 
        print("You will need to add a school/setup master secret keys etc."\
              "\nPress enter to close the program. Run Debugging Manager GUI to start step 2. Then run the main program again.  ")
        input("\n\nThe program is waiting for an enter....\n\n>>> ") 
        sys.exit()



    def start(self):
        print("Added Cross Platform Support")
        self.management = sqlite3.connect(str(PROJECT_ROOT / "data" / "SCH.DB"))
        self.manage = self.management.cursor()

    def clean_up(self):
        self.manage.execute("DROP TABLE IF EXISTS SCH")
        table_creation_query = """
        CREATE TABLE SCH (
            school_internal_id INT,
            registered_currently BIT,
            admin_email VARCHAR(255),
            add_student_key VARCHAR(255),
            secure_add_staff_key VARCHAR(255),
            admin_teacher_id INT,
            school_name VARCHAR(255),
            school_folder_id INT
        );
    """
        self.manage.execute(table_creation_query)
        self.management.commit()
        print("Table is Ready")
   
    def add_sch(self, admin_email, student_key, secure_add_staff_key, school_name):
        try: self.management #will hopefully catch a incorrect use of this module.
        except: self.start()
        internal_id = self.get_current_id()
        self.increment_id()
        school_id = internal_id
        base_dir = PROJECT_ROOT / "data" / "schools"
        this_school = base_dir / f"{school_id}"
        this_school.mkdir(parents=True, exist_ok=True)
        with open((this_school/"safetheehee.michael_jackson"), "wb") as f:
            from cryptography.fernet import Fernet
            pickle.dump(Fernet.generate_key(), f)
        secure_add_staff_key = self.hash_(False, secure_add_staff_key, (this_school/"safetheehee.michael_jackson"))
        intelligent_id = None #Not implemented (Instead of heuristically placing school id folders by numbers, this would allow a removed school say with id 6 to exist and the new school would be given this folder to be more efficient... It will require complex cleaning so I will implement this later if I do ever...)
        sql = ''' INSERT INTO SCH(school_internal_id, registered_currently, admin_email, add_student_key, secure_add_staff_key, admin_teacher_id, school_name, school_folder_id)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?)'''
        self.manage.execute(
            sql,
            (
                internal_id,
                1,
                admin_email,
                student_key,
                secure_add_staff_key,
                None,
                school_name,
                internal_id if self.HEURISTIC_ID_METHOD == True else intelligent_id,
            ),
        )
        self.management.commit()
        this_sch_files = this_school / "files"
        this_sch_files.mkdir(parents=True, exist_ok=True)
        this_sch_cards = this_school / "cards"
        this_sch_cards.mkdir(parents=True, exist_ok=True)
        this_sch_posts = this_school / "posts"
        this_sch_posts.mkdir(parents=True, exist_ok=True)
        this_sch_lessons = this_school / "lessons"
        this_sch_lessons.mkdir(parents=True, exist_ok=True)

        

        this_school_accountsDB = this_school / "Accounts.db"
        default_table_sql_accounts = """
        PRAGMA foreign_keys = ON;

        CREATE TABLE IF NOT EXISTS ACC (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacherX_or_studentY BIT NOT NULL,
            username VARCHAR(255) NOT NULL UNIQUE,
            password_hashed VARCHAR(255) NOT NULL,
            Unique_poster_id VARCHAR(255),
            staff_type INT
        );

        CREATE TABLE IF NOT EXISTS CLS (
            class_id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_name VARCHAR(255) NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS ACCOUNT_CLASS_ROLES (
            account_id INT NOT NULL,
            class_id INT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('member', 'manager')),
            PRIMARY KEY (account_id, class_id),
            FOREIGN KEY (account_id) REFERENCES ACC(id) ON DELETE CASCADE,
            FOREIGN KEY (class_id) REFERENCES CLS(class_id) ON DELETE CASCADE
        );
        """
        with sqlite3.connect(this_school_accountsDB) as accm:
            accm.execute("PRAGMA foreign_keys = ON")
            if default_table_sql_accounts.strip():
                accm.executescript(default_table_sql_accounts)
                accm.commit()
        


    def change_admin_teacher(self, school_name, teacher_id):
        sql = f"""UPDATE SCH
        SET admin_teacher_id = {teacher_id}
        WHERE school_name = {school_name}"""
        self.manage.execute(sql)
        self.manage.commit()

    def close_table(self):
        self.management.close()

    def fetch(self, data, condition):
        sql = f"SELECT {data} FROM SCH WHERE {condition}"
        self.manage.execute(sql)
        return self.manage.fetchone()

class accmgr(Inherit_Utilities):
    def __init__(self, school_name, school_internal_id):
        self.sch = school_internal_id
        self.name = school_name
        self.path = PROJECT_ROOT / "data" / "schools" / f"{school_internal_id}"
        print(f"Started account monitoring for {school_name} inside folder {school_internal_id}")
        self.root_data = PROJECT_ROOT / "data"
        directory_of_acc = self.root_data/"schools"/f"{school_internal_id}"
        print(f"Directory Exist State: {directory_of_acc.exists()}...")
        if not directory_of_acc.exists(): Exception("Unable to monitor non-existant folder....")
        self.instance = directory_of_acc/"Accounts.db"
    def load_key(self):
        with open(self.path/"safetheehee.michael_jackson", "rb") as f:
            return pickle.load(f)
    def authenticate(self, username, password, school_id):
        directory = PROJECT_ROOT / "data" / "schools" / f"{school_id}"
        with sqlite3.connect(self.instance) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(
                "SELECT id, username, password_hashed, teacherX_or_studentY, staff_type "
                "FROM ACC WHERE username = ?",
                (username,),
            )
            row = cur.fetchone()

        if row is None:
            return None

        stored_hash = row["password_hashed"]
        if self.hash_(True, stored_hash, (directory/"safetheehee.michael_jackson")) != password.encode("utf-8"):
            return None

        return {
            "id": row["id"],
            "username": row["username"],
            "role": "teacher" if row["teacherX_or_studentY"] == 0 else "student",
            "staff_type": row["staff_type"],
        }    

    def get_key(self, teacher1_student0, internal_id):
        if teacher1_student0 == 1: part = "secure_add_staff_key" 
        else: part = "add_student_key"
        with sqlite3.connect(self.root_data/"SCH.db") as accm:
            acc = accm.cursor()
            sql = f"SELECT {part} FROM SCH WHERE school_internal_id = ?"
            acc.execute(sql, (internal_id,))
            row = acc.fetchone()
            return row[0] if row is not None else None
    def get_teacher_id(self, username):
        with sqlite3.connect(self.instance) as accm:
            acc = accm.cursor()
            sql = "SELECT id FROM ACC WHERE username = ?"
            acc.execute(sql, (username,))
            row = acc.fetchone()
            return row[0] if row is not None else None
    def get_new_unique_id(self):
        import uuid
        poster_id = uuid.uuid4().hex
        print(f"new account given poster id: {poster_id}")  
        #There is no need to check as uuid generation is 2^122 so collision is virtually impossible. 
        #This is heuristic approach, a foolproof way would require checks however for the sake of
        #efficiency and lesser hardware usage, the uuid method without checks is the most suitable.
        return poster_id
    def fetch(self, data, table, condition):
        with sqlite3.connect(self.instance) as accm:
            acc = accm.cursor()
            sql = f"SELECT {data} FROM {table} WHERE {condition}"
            acc.execute(sql)
            row = acc.fetchone()
            return row[0] if row is not None else None
    def add_teacher(self, username, password, staff_level, secure_add_staff_key):
        #Adds a teacher to the Remi School 
        staff_key = self.get_key(1, self.sch)
        expected_staff_key = self.hash_(True, staff_key, self.path/"safetheehee.michael_jackson") if staff_key is not None else None
        provided_staff_key = secure_add_staff_key if isinstance(secure_add_staff_key, bytes) else secure_add_staff_key.encode("utf-8")
        if provided_staff_key == expected_staff_key:
            print(f"Adding a teacher to {self.name}")
            with sqlite3.connect(self.instance) as accm:
                accm.execute("PRAGMA foreign_keys = ON")
                sql = """INSERT INTO ACC(teacherX_or_studentY, username, password_hashed, Unique_poster_id, staff_type)
                Values (?, ?, ?, ?, ?)"""
                poster_id_generated = self.get_new_unique_id()
                password_hashed = self.hash_(False, password, self.path/"safetheehee.michael_jackson")
                values = (0, username, password_hashed, poster_id_generated, staff_level)
                accm.execute(sql,values)
                accm.commit()
            return True

        return False
    def add_student(self, username, password, staff_level, add_student_key):
        #Adds a student to the Remi School 
        student_key = self.get_key(0, self.sch)
        if student_key is None:
            return False

        expected_student_key = student_key if isinstance(student_key, bytes) else student_key.encode("utf-8")
        provided_student_key = add_student_key if isinstance(add_student_key, bytes) else add_student_key.encode("utf-8")

        if provided_student_key == expected_student_key:
            print(f"Adding a student to {self.name}")
            with sqlite3.connect(self.instance) as accm:
                accm.execute("PRAGMA foreign_keys = ON")
                sql = """INSERT INTO ACC(teacherX_or_studentY, username, password_hashed, Unique_poster_id, staff_type)
                Values (?, ?, ?, ?, ?)"""
                password_hashed = self.hash_(False, password, self.path/"safetheehee.michael_jackson")
                poster_id_generated = self.get_new_unique_id()
                values = (1, username, password_hashed, poster_id_generated, staff_level)
                accm.execute(sql,values)
                accm.commit()
            return True

        return False

        
