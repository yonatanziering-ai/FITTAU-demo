import mysql.connector  # הספרייה שמדברת עם MySQL
from contextlib import contextmanager  # מאפשר לכתוב with על פונקציה שלנו
from flask import current_app, g  # current_app זה האתר שרץ עכשיו, g זה מקום לשמור דברים לבקשה אחת


# שכבה 1: חיבור אחד לכל בקשה, נשמר ב-g
def get_db():
    if "db" not in g:  # אם עוד לא התחברנו בבקשה הזאת
        g.db = mysql.connector.connect(**current_app.config["DB_CONFIG"],  # מתחברים עם הפרטים מהגדרות הסביבה
                                       autocommit=True)  # כל שינוי נשמר במסד מיד
    return g.db  # כל מי שמבקש מקבל את אותו חיבור


# סוגר את החיבור בסוף כל בקשה
def close_db(exc=None):
    db = g.pop("db", None)  # מוציאים את החיבור מ-g, ואם לא היה אז None
    if db is not None:  # אם בכלל נפתח חיבור
        db.close()  # סוגרים אותו


def init_app(app):
    app.teardown_appcontext(close_db)  # אומרים ל-Flask להריץ את close_db בסוף כל בקשה


# שכבה 2: סמן אחד לכל פעולה
@contextmanager
def get_cursor():
    cursor = get_db().cursor(dictionary=True, buffered=True)  # כל שורה תחזור כמילון, למשל row["first_name"]
    try:
        yield cursor  # נותנים את הסמן למי שכתב with
    finally:
        cursor.close()  # בסוף סוגרים אותו, גם אם הייתה שגיאה


# שכבה 3: פונקציות עזר
def query(sql, params=()):  # לשאילתה שמחזירה הרבה שורות
    with get_cursor() as cur:  # לוקחים סמן, והוא נסגר לבד בסוף
        cur.execute(sql, params)  # שולחים את הפקודה, וכל %s מתמלא מ-params לפי הסדר
        return cur.fetchall()  # רשימה של מילונים


def query_one(sql, params=()):  # לשאילתה שמחזירה שורה אחת
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()  # מילון אחד, או None אם לא נמצא כלום


def execute(sql, params=()):  # בשביל UPDATE ו-DELETE
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.rowcount  # כמה שורות השתנו


def insert(sql, params=()):  # בשביל INSERT
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.lastrowid  # המספר של השורה החדשה, אם יש מספור אוטומטי


@contextmanager
def transaction():
    connection = get_db()
    connection.start_transaction()
    try:
        yield
    except BaseException:
        connection.rollback()
        raise
    else:
        connection.commit()
