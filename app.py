import os
from pathlib import Path
from datetime import timedelta, date, datetime

import click
from cachelib.file import FileSystemCache
from flask import Flask, abort, render_template, redirect, request, session
from flask_session import Session
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

import db
from settings import load_settings

app = Flask(__name__)
app.config.update(load_settings())
sessions = Path(app.instance_path) / 'sessions'
sessions.mkdir(mode=0o700, parents=True, exist_ok=True)
app.config.update(
    SESSION_TYPE='cachelib',
    SESSION_CACHELIB=FileSystemCache(str(sessions)),
    SESSION_PERMANENT=True,
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=10),
    SESSION_REFRESH_EACH_REQUEST=True,
)
if os.environ.get('RENDER') == 'true':
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)
Session(app)
CSRFProtect(app)
db.init_app(app)


@app.get('/healthz')
def healthz():
    # Process check only. Do not expose database state to unauthenticated requests.
    return 'ok', 200


@app.cli.command('create-manager')
@click.option('--manager-id', prompt=True)
@click.option('--first-name', prompt=True)
@click.option('--last-name', prompt=True)
@click.option('--phone', prompt=True)
@click.option('--birth-date', prompt=True, type=click.DateTime(formats=['%Y-%m-%d']))
@click.option('--email', prompt=True)
@click.password_option()
def create_manager(manager_id, first_name, last_name, phone, birth_date, email, password):
    """Create a manager in a fresh demo database; no built-in accounts."""
    if (not 1 <= len(manager_id) <= 9 or not 1 <= len(first_name) <= 50
            or not 1 <= len(last_name) <= 50 or not 1 <= len(phone) <= 10
            or not 1 <= len(email) <= 100 or '@' not in email
            or not 15 <= len(password) <= 128):
        raise click.ClickException('Invalid field length, email or password. Use a 15–128 character password.')
    if db.query_one('SELECT user_id FROM app_user WHERE user_id = %s OR email = %s',
                    (manager_id, email)):
        raise click.ClickException('User ID or email already exists.')
    hashed = generate_password_hash(password)
    with db.transaction():
        db.insert('INSERT INTO app_user (user_id, first_name, last_name, phone_num, birth_date, email, password_hash) '
                  'VALUES (%s, %s, %s, %s, %s, %s, %s)',
                  (manager_id, first_name, last_name, phone, birth_date.date(), email, hashed))
        db.insert('INSERT INTO manager (manager_id) VALUES (%s)', (manager_id,))
    click.echo('Manager created.')


# עמוד הבית
@app.route('/')
def home():
    # לא מחובר: מעבר להתחברות
    if not session.get("user_id"):
        return redirect("/login")

    # שליפת פרטי המשתמש לפי ת.ז
    user = db.query_one("SELECT * FROM app_user WHERE user_id = %s", (session["user_id"],))

    # שליפת שורת המתאמן (למנהל: None)
    trainee = db.query_one("SELECT * FROM trainee WHERE trainee_id = %s", (session["user_id"],))
    return render_template("home.html", user=user, trainee=trainee)



# עמוד ההרשמה
@app.route('/register', methods=["GET", "POST"])
def register():
    if not app.config["ALLOW_DEMO_SIGNUP"]:
        abort(404)

    # כבר מחובר: מעבר לעמוד הבית
    if session.get("user_id"):
        return redirect("/")

    # POST אומר שמילאו את הטופס ולחצו "הירשם"
    if request.method == "POST":
        # לוקחים כל שדה מהטופס לפי ה-name שלו ב-HTML
        first_name = request.form.get("first_name")
        last_name = request.form.get("last_name")
        id_number = request.form.get("id_number")
        phone = request.form.get("phone")
        birth_date = request.form.get("birth_date")
        email = request.form.get("email")
        password = request.form.get("password", "")
        fields = ((first_name, 50), (last_name, 50), (id_number, 9), (phone, 10),
                  (birth_date, 10), (email, 100), (request.form.get("city"), 50),
                  (request.form.get("street"), 50), (request.form.get("house_number"), 10))
        try:
            date.fromisoformat(birth_date or "")
        except ValueError:
            return render_template("register.html", message="תאריך הלידה אינו תקין", form=request.form), 400
        if (any(not value or len(value) > limit for value, limit in fields)
                or "@" not in email or not 15 <= len(password) <= 128):
            return render_template("register.html", message="יש לבדוק את הפרטים ואת אורך הסיסמה (15–128 תווים)",
                                   form=request.form), 400

        # בדיקה: האם הת.ז או האימייל כבר קיימים? (לפני השמירה)
        existing = db.query_one("SELECT * FROM app_user WHERE user_id = %s", (id_number,))
        if existing:  # אם חזרה שורה, הת.ז כבר תפוסה
            return render_template("register.html", message="תעודת הזהות כבר רשומה במערכת",
                                   form=request.form)  # מחזירים את מה שהוקלד

        existing = db.query_one("SELECT * FROM app_user WHERE email = %s", (email,))
        if existing:
            return render_template("register.html", message="האימייל כבר רשום במערכת",
                                   form=request.form)  # מחזירים את מה שהוקלד

        # החלק של המתאמן (חייב לבוא אחרי app_user, בגלל ה-FOREIGN KEY)
        city = request.form.get("city")
        street = request.form.get("street")
        house_number = request.form.get("house_number")

        # הצהרת בריאות: 'yes' אם סימנו V, אחרת 'no'
        if request.form.get("signed_health") == "yes":
            signed_health = "yes"
        else:
            signed_health = "no"

        hashed = generate_password_hash(password)
        with db.transaction():
            db.insert("INSERT INTO app_user (user_id, first_name, last_name, phone_num, birth_date, email, password_hash) "
                      "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                      (id_number, first_name, last_name, phone, birth_date, email, hashed))
            db.insert("INSERT INTO trainee (trainee_id, city, street, house_num, registration_date, signed_health) "
                      "VALUES (%s, %s, %s, %s, %s, %s)",
                      (id_number, city, street, house_number, date.today(), signed_health))

        return redirect("/pending")  # עוברים לעמוד ההמתנה (ככה F5 לא שולח את הטופס שוב)
    return render_template("register.html", form={})  # כניסה רגילה: טופס ריק


# עמוד "ממתין לאישור מנהל" (מגיעים אליו אחרי הרשמה)
@app.route('/pending')
def pending():
    return render_template("pending.html")


# עמוד ההתחברות
@app.route('/login', methods=["GET", "POST"])
def login():
    # כבר מחובר: מעבר לעמוד הבית
    if session.get("user_id"):
        return redirect("/")

    # לחצו "התחברות"
    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        user = None
        if 1 <= len(email) <= 100 and 1 <= len(password) <= 128:
            user = db.query_one("SELECT user_id, password_hash FROM app_user WHERE email = %s", (email,))
        if not user or not check_password_hash(user["password_hash"], password):
            return render_template("login.html", message="אימייל או סיסמה שגויים", kind="error")

        trainee = db.query_one("SELECT is_approved FROM trainee WHERE trainee_id = %s", (user["user_id"],))
        manager = db.query_one("SELECT manager_id FROM manager WHERE manager_id = %s", (user["user_id"],))
        if bool(trainee) == bool(manager):
            return render_template("login.html", message="אימייל או סיסמה שגויים", kind="error")
        if trainee and trainee["is_approved"] != "yes":
            return render_template("login.html", message="החשבון שלך ממתין לאישור מנהל", kind="notice")

        session.clear()
        session.permanent = True
        session["user_id"] = user["user_id"]
        session["role"] = "trainee" if trainee else "manager"
        app.session_interface.regenerate(session)

        # מעבר לעמוד הבית
        return redirect("/")

    # כניסה רגילה: הצגת הטופס
    return render_template("login.html")


# התנתקות
@app.post('/logout')
def logout():
    session.clear()
    return redirect('/login')


# הצהרת בריאות
@app.route('/health', methods=["GET", "POST"])
def health():
    # לא מחובר: מעבר להתחברות
    if not session.get("user_id"):
        return redirect("/login")

    # לחצו "חתימה": עדכון במסד
    if request.method == "POST":
        db.execute("UPDATE trainee SET signed_health = 'yes' WHERE trainee_id = %s", (session["user_id"],))
        return redirect("/")

    return render_template("health.html")


# אישור מתאמנים (מנהל בלבד)
@app.route('/approve')
def approve():
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    # רשימת המתאמנים שממתינים לאישור
    trainees = db.query("SELECT * FROM app_user JOIN trainee ON app_user.user_id = trainee.trainee_id "
                        "WHERE trainee.is_approved = 'no'")
    return render_template("approve.html", trainees=trainees)


# אישור מתאמן אחד (מנהל בלבד)
@app.route('/approve/<id_number>', methods=["POST"])
def approve_trainee(id_number):
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    # עדכון במסד: המתאמן אושר
    db.execute("UPDATE trainee SET is_approved = 'yes' WHERE trainee_id = %s", (id_number,))
    return redirect("/approve")


# המנוי שלי (מתאמן בלבד)
@app.route('/membership')
def membership():
    # לא מחובר: מעבר להתחברות
    if not session.get("user_id"):
        return redirect("/login")

    # לא מתאמן (מנהל): מעבר לעמוד הבית
    if session.get("role") != "trainee":
        return redirect("/")

    # כל הרכישות של המתאמן, מהישנה לחדשה
    purchases = get_purchases(session["user_id"])

    # מעבר על הרכישות: מה המצב היום?
    today = date.today()
    active = False      # יש מנוי שמכסה את היום?
    next_start = None   # מנוי שנרכש מראש ועוד לא התחיל
    last_end = None     # היום האחרון של המנוי האחרון
    for purchase in purchases:
        if purchase["start_date"] <= today <= purchase["end_date"]:
            active = True
        if purchase["start_date"] > today and next_start is None:
            next_start = purchase["start_date"]
        last_end = purchase["end_date"]

    # שורת המתאמן: האם חתם על הצהרת בריאות?
    trainee = db.query_one("SELECT * FROM trainee WHERE trainee_id = %s", (session["user_id"],))

    # כל מסלולי המנוי (חודשי ושנתי) עם המחירים
    plans = db.query("SELECT * FROM membership_plan")
    return render_template("membership.html", plans=plans, purchases=purchases, trainee=trainee,
                           active=active, next_start=next_start, last_end=last_end)


# רכישת מנוי (מתאמן בלבד)
@app.route('/buy/<plan_name>', methods=["POST"])
def buy(plan_name):
    # לא מחובר: מעבר להתחברות
    if not session.get("user_id"):
        return redirect("/login")

    # לא מתאמן (מנהל): מעבר לעמוד הבית
    if session.get("role") != "trainee":
        return redirect("/")

    # לא חתם על הצהרת בריאות: קודם חותמים
    trainee = db.query_one("SELECT * FROM trainee WHERE trainee_id = %s", (session["user_id"],))
    if trainee["signed_health"] == "no":
        return redirect("/health")

    # המסלול שנבחר (אם אין כזה: חזרה לעמוד המנוי)
    plan = db.query_one("SELECT * FROM membership_plan WHERE plan_name = %s", (plan_name,))
    if not plan:
        return redirect("/membership")

    # תאריך התחלה: היום, או היום שאחרי סוף המנוי האחרון (אם עוד לא נגמר)
    today = date.today()
    start_date = today
    purchases = get_purchases(session["user_id"])
    if purchases and purchases[-1]["end_date"] >= today:
        start_date = purchases[-1]["end_date"] + timedelta(days=1)

    # שמירת הרכישה (הסכום = המחיר של היום, מועד הרכישה = עכשיו)
    db.insert("INSERT INTO purchase (plan_name, trainee_id, start_date, purchase_datetime, amount_paid) "
              "VALUES (%s, %s, %s, %s, %s)",
              (plan_name, session["user_id"], start_date, datetime.now(), plan["price"]))
    return redirect("/membership")


# כל הרכישות של מתאמן, עם היום האחרון של כל מנוי
def get_purchases(trainee_id):
    purchases = db.query("SELECT purchase.plan_name, purchase.start_date, purchase.amount_paid, membership_plan.duration_months "
                         "FROM purchase JOIN membership_plan ON purchase.plan_name = membership_plan.plan_name "
                         "WHERE purchase.trainee_id = %s ORDER BY purchase.start_date",
                         (trainee_id,))
    for purchase in purchases:
        purchase["end_date"] = membership_end(purchase["start_date"], purchase["duration_months"])
    return purchases


# היום האחרון של מנוי: מוסיפים חודשים לתאריך ההתחלה, ואז יום אחד אחורה
def membership_end(start_date, months):
    # החודש והשנה אחרי ההוספה (חודש 13 = ינואר של השנה הבאה)
    month = start_date.month + months
    year = start_date.year
    while month > 12:
        month = month - 12
        year = year + 1

    # היום האחרון בחודש הזה = היום שלפני ה-1 בחודש שאחריו
    if month == 12:
        first_of_next = date(year + 1, 1, 1)
    else:
        first_of_next = date(year, month + 1, 1)
    last_day = (first_of_next - timedelta(days=1)).day

    # אם אין יום כזה בחודש (למשל 31 בפברואר): לוקחים את היום האחרון של החודש
    day = min(start_date.day, last_day)
    return date(year, month, day) - timedelta(days=1)


# מנוי בתוקף = חתם על הצהרת בריאות + יש רכישה שמכסה את היום
def has_valid_membership(trainee_id):
    trainee = db.query_one("SELECT * FROM trainee WHERE trainee_id = %s", (trainee_id,))
    if trainee["signed_health"] == "no":
        return False

    today = date.today()
    for purchase in get_purchases(trainee_id):
        if purchase["start_date"] <= today <= purchase["end_date"]:
            return True
    return False


# ===== לוח אימונים (חלק 5) =====

# משך כל אימון בדקות (אחיד לכל האימונים, החלטת הקבוצה)
TRAINING_MINUTES = 60

# מקומות באימון רגיל (באימון מיוחד: לפי סוג האימון)
REGULAR_MAX = 20


# מתי האימון מתחיל: חצות של יום האימון + שעת ההתחלה
def start_of(training):
    day = training["training_date"]
    return datetime(day.year, day.month, day.day) + training["start_time"]


# כל האימונים שמתחילים ב-14 הימים הקרובים, מהרגע הזה
def get_window_trainings():
    # מהמסד: כל האימונים מהיום ועד עוד 14 יום (סינון לפי תאריך בלבד)
    today = date.today()
    rows = db.query("SELECT training.training_id, training.training_date, fixed_slot.start_time, fixed_slot.slot_type, "
                    "trainer.first_name, trainer.last_name, "
                    "special_type.type_name, special_type.difficulty, special_type.max_participants, special_type.price "
                    "FROM training "
                    "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                    "JOIN trainer ON training.trainer_id = trainer.trainer_id "
                    "LEFT JOIN special_training ON training.training_id = special_training.training_id "
                    "LEFT JOIN special_type ON special_training.type_id = special_type.type_id "
                    "WHERE training.training_date BETWEEN %s AND %s "
                    "ORDER BY training.training_date, fixed_slot.start_time",
                    (today, today + timedelta(days=14)))

    # בפייתון: רק מה שעוד לא התחיל ומתחיל עד עוד 14 יום בדיוק
    now = datetime.now()
    trainings = []
    for training in rows:
        if now < start_of(training) <= now + timedelta(days=14):
            # שעת הסיום = שעת ההתחלה + משך האימון
            training["end_time"] = training["start_time"] + timedelta(minutes=TRAINING_MINUTES)

            # כמה מקומות פנויים (לפי הרשמות פעילות בלבד)
            taken = db.query_one("SELECT COUNT(*) AS taken FROM registration "
                                 "WHERE training_id = %s AND reg_status = 'active'",
                                 (training["training_id"],))
            if training["slot_type"] == "special":
                training["free"] = training["max_participants"] - taken["taken"]
            else:
                training["free"] = REGULAR_MAX - taken["taken"]
            trainings.append(training)
    return trainings


# עמוד הלוח, עם הודעה אם יש (משמש גם את /schedule וגם את /book)
def show_schedule(message):
    trainings = get_window_trainings()

    # ההרשמות שלי: מספר אימון -> סטטוס (active / cancelled)
    my_status = {}
    rows = db.query("SELECT training_id, reg_status FROM registration WHERE trainee_id = %s",
                    (session["user_id"],))
    for row in rows:
        my_status[row["training_id"]] = row["reg_status"]

    return render_template("schedule.html", trainings=trainings, my_status=my_status, message=message)


# ===== כללי ההרשמה =====

# כמה אימונים רגילים מותר בשבוע, וכמה מיוחדים בחינם בחודש
WEEKLY_REGULAR_LIMIT = 3
FREE_SPECIALS_PER_MONTH = 2


# יום ראשון של השבוע שבו נמצא התאריך (weekday: שני=0 ... ראשון=6)
def week_start(day):
    return day - timedelta(days=(day.weekday() + 1) % 7)


# כמה הרשמות פעילות לאימונים רגילים יש למתאמן בשבוע של התאריך (ראשון עד שבת)
def count_regular_in_week(trainee_id, day):
    sunday = week_start(day)
    row = db.query_one("SELECT COUNT(*) AS amount FROM registration "
                       "JOIN training ON registration.training_id = training.training_id "
                       "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                       "WHERE registration.trainee_id = %s AND registration.reg_status = 'active' "
                       "AND fixed_slot.slot_type = 'regular' "
                       "AND training.training_date BETWEEN %s AND %s",
                       (trainee_id, sunday, sunday + timedelta(days=6)))
    return row["amount"]


# כמה הרשמות פעילות בחינם לאימונים מיוחדים יש למתאמן בחודש של התאריך
def count_free_specials_in_month(trainee_id, day):
    # היום הראשון בחודש, והיום האחרון = היום שלפני ה-1 בחודש הבא
    first = date(day.year, day.month, 1)
    if day.month == 12:
        last = date(day.year + 1, 1, 1) - timedelta(days=1)
    else:
        last = date(day.year, day.month + 1, 1) - timedelta(days=1)

    row = db.query_one("SELECT COUNT(*) AS amount FROM registration "
                       "JOIN training ON registration.training_id = training.training_id "
                       "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                       "WHERE registration.trainee_id = %s AND registration.reg_status = 'active' "
                       "AND fixed_slot.slot_type = 'special' AND registration.amount_paid IS NULL "
                       "AND training.training_date BETWEEN %s AND %s",
                       (trainee_id, first, last))
    return row["amount"]


# לוח אימונים ל-14 יום (מתאמן עם מנוי בתוקף)
@app.route('/schedule')
def schedule():
    # לא מחובר: מעבר להתחברות
    if not session.get("user_id"):
        return redirect("/login")

    # לא מתאמן (מנהל): מעבר לעמוד הבית
    if session.get("role") != "trainee":
        return redirect("/")

    # אין מנוי בתוקף: מעבר לעמוד המנוי
    if not has_valid_membership(session["user_id"]):
        return redirect("/membership")

    return show_schedule("")


# הרשמה לאימון (מתאמן עם מנוי בתוקף)
@app.route('/book/<int:training_id>', methods=["POST"])
def book(training_id):
    # לא מחובר: מעבר להתחברות
    if not session.get("user_id"):
        return redirect("/login")

    # לא מתאמן (מנהל): מעבר לעמוד הבית
    if session.get("role") != "trainee":
        return redirect("/")

    # אין מנוי בתוקף: מעבר לעמוד המנוי
    if not has_valid_membership(session["user_id"]):
        return redirect("/membership")

    # האימון צריך להיות בלוח (בתוך 14 הימים ועוד לא התחיל)
    chosen = None
    for training in get_window_trainings():
        if training["training_id"] == training_id:
            chosen = training
    if not chosen:
        return show_schedule("אפשר להירשם רק לאימון ב-14 הימים הקרובים שעוד לא התחיל")

    # כבר נרשם לאימון הזה (גם אם ביטל: אי אפשר להירשם שוב)
    old = db.query_one("SELECT * FROM registration WHERE trainee_id = %s AND training_id = %s",
                       (session["user_id"], training_id))
    if old:
        return show_schedule("כבר נרשמת לאימון הזה בעבר")

    # אין מקום
    if chosen["free"] <= 0:
        return show_schedule("האימון מלא")

    # אימון רגיל: עד 3 הרשמות פעילות בשבוע של האימון
    if chosen["slot_type"] == "regular":
        if count_regular_in_week(session["user_id"], chosen["training_date"]) >= WEEKLY_REGULAR_LIMIT:
            return show_schedule("כבר יש לך 3 אימונים רגילים בשבוע הזה. אפשר להירשם לשבוע אחר או לאימון מיוחד")

    # אימון מיוחד: 2 בחינם בחודש של האימון, מהשלישי משלמים
    amount_paid = None  # None נשמר במסד כ-NULL, כלומר חינם
    if chosen["slot_type"] == "special":
        if count_free_specials_in_month(session["user_id"], chosen["training_date"]) >= FREE_SPECIALS_PER_MONTH:
            # לפני תשלום: מציגים את המחיר ומחכים לאישור (שדה נסתר confirm בטופס)
            if request.form.get("confirm") != "yes" or request.form.get("price") != str(chosen["price"]):
                return render_template("confirm_payment.html", training=chosen)
            amount_paid = chosen["price"]  # המחיר של היום נשמר, שינוי מחיר אחר כך לא משנה אותו

    # שמירת ההרשמה (מועד ההרשמה = עכשיו)
    db.insert("INSERT INTO registration (trainee_id, training_id, registration_datetime, reg_status, amount_paid) "
              "VALUES (%s, %s, %s, 'active', %s)",
              (session["user_id"], training_id, datetime.now(), amount_paid))
    return redirect("/my_registrations")


# ===== ההרשמות שלי וביטול (חלק 6) =====

# ההרשמות שלי (מתאמן עם מנוי בתוקף)
@app.route('/my_registrations')
def my_registrations():
    # לא מחובר: מעבר להתחברות
    if not session.get("user_id"):
        return redirect("/login")

    # לא מתאמן (מנהל): מעבר לעמוד הבית
    if session.get("role") != "trainee":
        return redirect("/")

    # אין מנוי בתוקף: מעבר לעמוד המנוי
    if not has_valid_membership(session["user_id"]):
        return redirect("/membership")

    # כל ההרשמות שלי עם פרטי האימון, מהחדש לישן
    registrations = db.query("SELECT registration.training_id, registration.reg_status, registration.amount_paid, "
                             "training.training_date, fixed_slot.start_time, fixed_slot.slot_type, special_type.type_name, "
                             "trainer.first_name, trainer.last_name "
                             "FROM registration "
                             "JOIN training ON registration.training_id = training.training_id "
                             "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                             "JOIN trainer ON training.trainer_id = trainer.trainer_id "
                             "LEFT JOIN special_training ON training.training_id = special_training.training_id "
                             "LEFT JOIN special_type ON special_training.type_id = special_type.type_id "
                             "WHERE registration.trainee_id = %s "
                             "ORDER BY training.training_date DESC, fixed_slot.start_time DESC",
                             (session["user_id"],))

    # לכל הרשמה: האם האימון עוד לא התחיל (רק אז מותר לבטל)
    now = datetime.now()
    for registration in registrations:
        registration["not_started"] = start_of(registration) > now

    return render_template("my_registrations.html", registrations=registrations)


# ביטול הרשמה (רק הרשמה פעילה לאימון שעוד לא התחיל)
@app.route('/cancel/<int:training_id>', methods=["POST"])
def cancel(training_id):
    # לא מחובר: מעבר להתחברות
    if not session.get("user_id"):
        return redirect("/login")

    # לא מתאמן (מנהל): מעבר לעמוד הבית
    if session.get("role") != "trainee":
        return redirect("/")

    # אין מנוי בתוקף: מעבר לעמוד המנוי
    if not has_valid_membership(session["user_id"]):
        return redirect("/membership")

    # ההרשמה הפעילה שלי לאימון הזה, עם התאריך והשעה של האימון
    registration = db.query_one("SELECT training.training_date, fixed_slot.start_time FROM registration "
                                "JOIN training ON registration.training_id = training.training_id "
                                "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                                "WHERE registration.trainee_id = %s AND registration.training_id = %s "
                                "AND registration.reg_status = 'active'",
                                (session["user_id"], training_id))

    # ביטול רק אם האימון עוד לא התחיל. ביטול = שינוי סטטוס, לא מחיקה (נשמר לדוחות)
    if registration and start_of(registration) > datetime.now():
        db.execute("UPDATE registration SET reg_status = 'cancelled' "
                   "WHERE trainee_id = %s AND training_id = %s",
                   (session["user_id"], training_id))
    return redirect("/my_registrations")


# ===== מסכי מנהל (חלק 8) =====

# פרטי המנויים: כל המתאמנים שאושרו, עם מצב המנוי (מנהל בלבד)
@app.route('/trainees')
def trainees():
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    rows = db.query("SELECT * FROM app_user JOIN trainee ON app_user.user_id = trainee.trainee_id "
                    "WHERE trainee.is_approved = 'yes' ORDER BY app_user.last_name, app_user.first_name")

    # לכל מתאמן: האם המנוי בתוקף היום, ומה היום האחרון של המנוי האחרון שלו
    today = date.today()
    valid_count = 0
    for trainee in rows:
        trainee["valid"] = False
        trainee["last_end"] = None
        for purchase in get_purchases(trainee["user_id"]):
            if purchase["start_date"] <= today <= purchase["end_date"] and trainee["signed_health"] == "yes":
                trainee["valid"] = True
            trainee["last_end"] = purchase["end_date"]
        if trainee["valid"]:
            valid_count = valid_count + 1

    return render_template("trainees.html", trainees=rows, valid_count=valid_count)


# עדכון מחירי המסלולים (מנהל בלבד)
@app.route('/prices', methods=["GET", "POST"])
def prices():
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    message = ""
    if request.method == "POST":
        plan_name = request.form.get("plan_name")

        # מחיר שהוא לא מספר (למשל ריק או abc): הודעה במקום קריסה (try/except מתרגול 9)
        try:
            price = float(request.form.get("price"))
        except (ValueError, TypeError):
            price = 0

        if price <= 0:
            message = "המחיר צריך להיות גדול מ-0"
        else:
            # רכישות ישנות לא משתנות: הסכום ששולם שמור בכל רכישה
            db.execute("UPDATE membership_plan SET price = %s WHERE plan_name = %s", (price, plan_name))
            message = "המחיר עודכן"

    plans = db.query("SELECT * FROM membership_plan")
    return render_template("prices.html", plans=plans, message=message)


# מאמנים: רשימה והוספה (מנהל בלבד)
@app.route('/trainers', methods=["GET", "POST"])
def trainers():
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    message = ""
    if request.method == "POST":
        trainer_id = request.form.get("trainer_id")
        existing = db.query_one("SELECT * FROM trainer WHERE trainer_id = %s", (trainer_id,))
        if existing:
            message = "כבר יש מאמן עם תעודת הזהות הזאת"
        else:
            db.insert("INSERT INTO trainer (trainer_id, first_name, last_name, phone_num, birth_date) "
                      "VALUES (%s, %s, %s, %s, %s)",
                      (trainer_id, request.form.get("first_name"), request.form.get("last_name"),
                       request.form.get("phone"), request.form.get("birth_date")))
            message = "המאמן נוסף"

    # כל המאמנים (גם מי שהוסר), ולכל אחד: הסוגים שהוא מוסמך להם
    rows = db.query("SELECT * FROM trainer ORDER BY last_name, first_name")
    for trainer in rows:
        trainer["types"] = db.query("SELECT special_type.type_name FROM certification "
                                    "JOIN special_type ON certification.type_id = special_type.type_id "
                                    "WHERE certification.trainer_id = %s ORDER BY special_type.type_name",
                                    (trainer["trainer_id"],))
    return render_template("trainers.html", trainers=rows, message=message)


# הסרת מאמן: שומרים תאריך הסרה, לא מוחקים (מנהל בלבד)
@app.route('/trainers/<trainer_id>/remove', methods=["POST"])
def remove_trainer(trainer_id):
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    # רק מאמן שעוד לא הוסר. אימונים שכבר שובצו לו נשארים כמו שהם
    db.execute("UPDATE trainer SET removal_date = %s WHERE trainer_id = %s AND removal_date IS NULL",
               (date.today(), trainer_id))
    return redirect("/trainers")


# עמוד מאמן אחד עם ההסמכות שלו, עם הודעה אם יש
def show_trainer(trainer_id, message):
    trainer = db.query_one("SELECT * FROM trainer WHERE trainer_id = %s", (trainer_id,))
    if not trainer:
        return redirect("/trainers")

    # הסוגים שהוא מוסמך להם
    certified = db.query("SELECT special_type.type_id, special_type.type_name FROM certification "
                         "JOIN special_type ON certification.type_id = special_type.type_id "
                         "WHERE certification.trainer_id = %s ORDER BY special_type.type_name",
                         (trainer_id,))

    # הסוגים שעוד אין לו הסמכה אליהם (בשביל רשימת ההוספה)
    certified_ids = []
    for row in certified:
        certified_ids.append(row["type_id"])
    others = []
    for special in db.query("SELECT * FROM special_type ORDER BY type_name"):
        if special["type_id"] not in certified_ids:
            others.append(special)

    return render_template("trainer.html", trainer=trainer, certified=certified, others=others,
                           message=message)


# עמוד מאמן (מנהל בלבד)
@app.route('/trainers/<trainer_id>')
def trainer_page(trainer_id):
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")
    return show_trainer(trainer_id, "")


# הוספת הסמכה למאמן (מנהל בלבד)
@app.route('/trainers/<trainer_id>/certify', methods=["POST"])
def certify(trainer_id):
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    type_id = request.form.get("type_id")
    existing = db.query_one("SELECT * FROM certification WHERE trainer_id = %s AND type_id = %s",
                            (trainer_id, type_id))
    if not existing:
        db.insert("INSERT INTO certification (trainer_id, type_id) VALUES (%s, %s)", (trainer_id, type_id))
    return redirect("/trainers/" + trainer_id)


# הסרת הסמכה: אסור אם המאמן משובץ לאימון עתידי מהסוג הזה (מנהל בלבד)
@app.route('/trainers/<trainer_id>/uncertify/<int:type_id>', methods=["POST"])
def uncertify(trainer_id, type_id):
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    # האימונים המיוחדים מהסוג הזה שהוא משובץ אליהם, מהיום והלאה
    rows = db.query("SELECT training.training_date, fixed_slot.start_time FROM training "
                    "JOIN special_training ON training.training_id = special_training.training_id "
                    "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                    "WHERE training.trainer_id = %s AND special_training.type_id = %s "
                    "AND training.training_date >= %s",
                    (trainer_id, type_id, date.today()))

    # אם אחד מהם עוד לא התחיל: אי אפשר להסיר
    now = datetime.now()
    for row in rows:
        if start_of(row) > now:
            return show_trainer(trainer_id, "אי אפשר להסיר את ההסמכה: המאמן משובץ לאימון עתידי מהסוג הזה. "
                                            "קודם מחליפים את המאמן באימון.")

    db.execute("DELETE FROM certification WHERE trainer_id = %s AND type_id = %s", (trainer_id, type_id))
    return redirect("/trainers/" + trainer_id)


# סוגי אימונים מיוחדים: רשימה, הוספה ועדכון (מנהל בלבד)
@app.route('/special_types', methods=["GET", "POST"])
def special_types():
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    message = ""
    if request.method == "POST":
        type_id = request.form.get("type_id")  # ריק = סוג חדש
        type_name = request.form.get("type_name")

        # מספרים מהטופס. אם משהו לא מספר: 0, ואז הבדיקות למטה מציגות הודעה במקום קריסה
        try:
            difficulty = int(request.form.get("difficulty"))
            max_participants = int(request.form.get("max_participants"))
            price = float(request.form.get("price"))
        except (ValueError, TypeError):
            difficulty = 0
            max_participants = 0
            price = 0

        # שם תפוס על ידי סוג אחר?
        same_name = db.query_one("SELECT * FROM special_type WHERE type_name = %s", (type_name,))

        if difficulty < 1 or difficulty > 5:
            message = "דרגת קושי היא מספר בין 1 ל-5"
        elif max_participants < 1 or max_participants > 20:
            message = "מספר משתתפים מירבי הוא בין 1 ל-20"
        elif price <= 0:
            message = "המחיר צריך להיות גדול מ-0"
        elif same_name and str(same_name["type_id"]) != type_id:
            message = "כבר יש סוג אימון בשם הזה"
        elif type_id:
            db.execute("UPDATE special_type SET type_name = %s, difficulty = %s, max_participants = %s, price = %s "
                       "WHERE type_id = %s",
                       (type_name, difficulty, max_participants, price, type_id))
            message = "הסוג עודכן"
        else:
            db.insert("INSERT INTO special_type (type_name, difficulty, max_participants, price) "
                      "VALUES (%s, %s, %s, %s)",
                      (type_name, difficulty, max_participants, price))
            message = "הסוג נוסף"

    types = db.query("SELECT * FROM special_type ORDER BY type_name")
    return render_template("special_types.html", types=types, message=message)


# לוח האימונים של המנהל: כל האימונים שעוד לא התחילו, גם מעבר ל-14 יום (מנהל בלבד)
@app.route('/manager_schedule')
def manager_schedule():
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")
    return show_manager_schedule("")


# עמוד הלוח של המנהל עם טופס קביעת אימון, עם הודעה אם יש
def show_manager_schedule(message):
    # מהמסד: כל האימונים מהיום והלאה, עם המאמן והמנהל ששיבץ (AS כי לשניהם יש first_name)
    rows = db.query("SELECT training.training_id, training.training_date, fixed_slot.start_time, fixed_slot.slot_type, "
                    "trainer.first_name AS trainer_first, trainer.last_name AS trainer_last, trainer.removal_date, "
                    "app_user.first_name AS manager_first, app_user.last_name AS manager_last, "
                    "special_type.type_name, special_type.difficulty, special_type.max_participants "
                    "FROM training "
                    "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                    "JOIN trainer ON training.trainer_id = trainer.trainer_id "
                    "JOIN app_user ON training.manager_id = app_user.user_id "
                    "LEFT JOIN special_training ON training.training_id = special_training.training_id "
                    "LEFT JOIN special_type ON special_training.type_id = special_type.type_id "
                    "WHERE training.training_date >= %s "
                    "ORDER BY training.training_date, fixed_slot.start_time",
                    (date.today(),))

    # בפייתון: רק מה שעוד לא התחיל, ולכל אימון: שעת סיום, רשומים, ואם הוא בחלון ההרשמה
    now = datetime.now()
    trainings = []
    for training in rows:
        if start_of(training) > now:
            training["end_time"] = training["start_time"] + timedelta(minutes=TRAINING_MINUTES)

            # כמה רשומים (הרשמות פעילות בלבד) ומה המקסימום
            taken = db.query_one("SELECT COUNT(*) AS taken FROM registration "
                                 "WHERE training_id = %s AND reg_status = 'active'",
                                 (training["training_id"],))
            training["taken"] = taken["taken"]
            if training["slot_type"] == "special":
                training["max"] = training["max_participants"]
            else:
                training["max"] = REGULAR_MAX

            # המתאמנים רואים אותו רק אם הוא מתחיל ב-14 הימים הקרובים
            training["in_window"] = start_of(training) <= now + timedelta(days=14)
            trainings.append(training)

    return render_template("manager_schedule.html", trainings=trainings, message=message,
                           slots=db.query("SELECT * FROM fixed_slot ORDER BY slot_type, slot_id"),
                           trainers=db.query("SELECT * FROM trainer WHERE removal_date IS NULL "
                                             "ORDER BY last_name, first_name"),
                           types=db.query("SELECT * FROM special_type ORDER BY type_name"))


# ===== שיבוץ אימונים (מנהל) =====

# שמות הימים לפי weekday() של פייתון (שני=0), כמו ב-ENUM של fixed_slot
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# האם המאמן מוסמך לסוג האימון המיוחד
def is_certified(trainer_id, type_id):
    row = db.query_one("SELECT * FROM certification WHERE trainer_id = %s AND type_id = %s",
                       (trainer_id, type_id))
    return row is not None


# קביעת אימון חדש: מועד קבוע + תאריך + מאמן פעיל (ובמיוחד: גם סוג) (מנהל בלבד)
@app.route('/add_training', methods=["POST"])
def add_training():
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    slot = db.query_one("SELECT * FROM fixed_slot WHERE slot_id = %s", (request.form.get("slot_id"),))
    trainer = db.query_one("SELECT * FROM trainer WHERE trainer_id = %s AND removal_date IS NULL",
                           (request.form.get("trainer_id"),))
    type_id = request.form.get("type_id")

    # התאריך מהטופס הוא טקסט כמו 2027-01-17. אם הוא לא תקין: הודעה במקום קריסה
    try:
        day = date.fromisoformat(request.form.get("training_date"))
    except (ValueError, TypeError):
        return show_manager_schedule("צריך לבחור תאריך תקין")

    if not slot:
        return show_manager_schedule("צריך לבחור מועד קבוע")
    if not trainer:
        return show_manager_schedule("צריך לבחור מאמן פעיל")

    # התאריך צריך ליפול על היום של המועד הקבוע, ובעתיד
    if DAY_NAMES[day.weekday()] != slot["day_of_week"]:
        return show_manager_schedule("המועד הזה הוא ביום " + slot["day_of_week"] + ", והתאריך שנבחר לא ביום הזה")
    if datetime(day.year, day.month, day.day) + slot["start_time"] <= datetime.now():
        return show_manager_schedule("אפשר לקבוע רק אימון שעוד לא התחיל")

    # בכל מועד קבוע לכל היותר אימון אחד בכל תאריך
    taken = db.query_one("SELECT * FROM training WHERE slot_id = %s AND training_date = %s",
                         (slot["slot_id"], day))
    if taken:
        return show_manager_schedule("כבר יש אימון במועד הזה בתאריך הזה")

    # אימון מיוחד: חייב סוג, והמאמן חייב להיות מוסמך לו
    if slot["slot_type"] == "special":
        if not type_id:
            return show_manager_schedule("באימון מיוחד צריך לבחור סוג אימון")
        if not is_certified(trainer["trainer_id"], type_id):
            return show_manager_schedule("המאמן לא מוסמך לסוג האימון הזה")

    # שמירה: האימון, ואז השורה שלו בטבלת הרגילים או המיוחדים
    training_id = db.insert("INSERT INTO training (trainer_id, manager_id, slot_id, training_date) "
                            "VALUES (%s, %s, %s, %s)",
                            (trainer["trainer_id"], session["user_id"], slot["slot_id"], day))
    if slot["slot_type"] == "special":
        db.insert("INSERT INTO special_training (training_id, type_id) VALUES (%s, %s)", (training_id, type_id))
    else:
        db.insert("INSERT INTO regular_training (training_id) VALUES (%s)", (training_id,))
    return show_manager_schedule("האימון נקבע")


# אימון אחד עם האפשרויות לשנות, עם הודעה אם יש
def show_training(training_id, message):
    training = db.query_one("SELECT training.training_id, training.training_date, training.trainer_id, "
                            "fixed_slot.start_time, fixed_slot.slot_type, fixed_slot.day_of_week, "
                            "special_training.type_id, special_type.type_name "
                            "FROM training "
                            "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                            "LEFT JOIN special_training ON training.training_id = special_training.training_id "
                            "LEFT JOIN special_type ON special_training.type_id = special_type.type_id "
                            "WHERE training.training_id = %s",
                            (training_id,))
    if not training:
        return redirect("/manager_schedule")

    taken = db.query_one("SELECT COUNT(*) AS taken FROM registration "
                         "WHERE training_id = %s AND reg_status = 'active'",
                         (training_id,))
    training["taken"] = taken["taken"]
    training["future"] = start_of(training) > datetime.now()

    # המאמנים שאפשר להחליף אליהם: פעילים, ובמיוחד רק מי שמוסמך לסוג
    if training["slot_type"] == "special":
        trainers = db.query("SELECT trainer.* FROM trainer "
                            "JOIN certification ON trainer.trainer_id = certification.trainer_id "
                            "WHERE certification.type_id = %s AND trainer.removal_date IS NULL "
                            "ORDER BY trainer.last_name, trainer.first_name",
                            (training["type_id"],))
    else:
        trainers = db.query("SELECT * FROM trainer WHERE removal_date IS NULL ORDER BY last_name, first_name")

    types = db.query("SELECT * FROM special_type ORDER BY type_name")
    return render_template("training.html", training=training, trainers=trainers, types=types, message=message)


# עמוד אימון אחד (מנהל בלבד)
@app.route('/training/<int:training_id>')
def training_page(training_id):
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")
    return show_training(training_id, "")


# החלפת מאמן באימון עתידי. נשמר המנהל שהחליף, וההרשמות נשארות (מנהל בלבד)
@app.route('/training/<int:training_id>/trainer', methods=["POST"])
def change_trainer(training_id):
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    training = db.query_one("SELECT training.training_date, fixed_slot.start_time, special_training.type_id "
                            "FROM training "
                            "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                            "LEFT JOIN special_training ON training.training_id = special_training.training_id "
                            "WHERE training.training_id = %s",
                            (training_id,))
    trainer = db.query_one("SELECT * FROM trainer WHERE trainer_id = %s AND removal_date IS NULL",
                           (request.form.get("trainer_id"),))

    if not training or start_of(training) <= datetime.now():
        return show_training(training_id, "אפשר להחליף מאמן רק באימון שעוד לא התחיל")
    if not trainer:
        return show_training(training_id, "צריך לבחור מאמן פעיל")
    if training["type_id"] and not is_certified(trainer["trainer_id"], training["type_id"]):
        return show_training(training_id, "המאמן לא מוסמך לסוג האימון הזה")

    db.execute("UPDATE training SET trainer_id = %s, manager_id = %s WHERE training_id = %s",
               (trainer["trainer_id"], session["user_id"], training_id))
    return show_training(training_id, "המאמן הוחלף")


# שינוי סוג של אימון מיוחד: רק אם אין הרשמות פעילות (מנהל בלבד)
@app.route('/training/<int:training_id>/type', methods=["POST"])
def change_type(training_id):
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")

    training = db.query_one("SELECT training.training_date, training.trainer_id, fixed_slot.start_time "
                            "FROM training "
                            "JOIN fixed_slot ON training.slot_id = fixed_slot.slot_id "
                            "JOIN special_training ON training.training_id = special_training.training_id "
                            "WHERE training.training_id = %s",
                            (training_id,))
    type_id = request.form.get("type_id")

    if not training or start_of(training) <= datetime.now():
        return show_training(training_id, "אפשר לשנות סוג רק באימון מיוחד שעוד לא התחיל")

    taken = db.query_one("SELECT COUNT(*) AS taken FROM registration "
                         "WHERE training_id = %s AND reg_status = 'active'",
                         (training_id,))
    if taken["taken"] > 0:
        return show_training(training_id, "אי אפשר לשנות סוג: יש לאימון הרשמות פעילות")
    if not is_certified(training["trainer_id"], type_id):
        return show_training(training_id, "המאמן של האימון לא מוסמך לסוג הזה. קודם מחליפים מאמן")

    db.execute("UPDATE special_training SET type_id = %s WHERE training_id = %s", (type_id, training_id))
    return show_training(training_id, "הסוג שונה")


# ===== דוחות למנהל =====

# עמוד הדוחות: מנויים, הכנסות, תפוסה, הרשמות וביטולים (מנהל בלבד)
@app.route('/reports')
def reports():
    # לא מנהל: מעבר לעמוד הבית
    if session.get("role") != "manager":
        return redirect("/")
    today = date.today()

    # דוח 1: מצב המתאמנים. פעיל = מנוי בתוקף היום + הצהרת בריאות חתומה
    approved = db.query("SELECT trainee_id FROM trainee WHERE is_approved = 'yes'")
    active_count = 0
    for trainee in approved:
        if has_valid_membership(trainee["trainee_id"]):
            active_count = active_count + 1
    pending = db.query_one("SELECT COUNT(*) AS amount FROM trainee WHERE is_approved = 'no'")
    summary = {"active": active_count,
               "not_active": len(approved) - active_count,
               "pending": pending["amount"]}

    # דוח 2: הכנסות לפי חודש התשלום. מנויים מ-purchase, תשלומים על מיוחדים מ-registration
    # תשלום על מיוחד נשאר גם אם ההרשמה בוטלה (לא מחזירים כסף), אז לא מסננים לפי סטטוס
    # הקיבוץ לחודשים בפייתון: מילון שהמפתח שלו הוא (שנה, חודש)
    months = {}
    payments = db.query("SELECT purchase_datetime AS paid_at, amount_paid, 'purchase' AS kind FROM purchase")
    payments = payments + db.query("SELECT registration_datetime AS paid_at, amount_paid, 'special' AS kind "
                                   "FROM registration WHERE amount_paid IS NOT NULL")
    for payment in payments:
        key = (payment["paid_at"].year, payment["paid_at"].month)
        if key not in months:
            months[key] = {"year": key[0], "month": key[1], "purchases": 0, "purchases_total": 0,
                           "specials": 0, "specials_total": 0, "total": 0}
        if payment["kind"] == "purchase":
            months[key]["purchases"] = months[key]["purchases"] + 1
            months[key]["purchases_total"] = months[key]["purchases_total"] + payment["amount_paid"]
        else:
            months[key]["specials"] = months[key]["specials"] + 1
            months[key]["specials_total"] = months[key]["specials_total"] + payment["amount_paid"]
        months[key]["total"] = months[key]["total"] + payment["amount_paid"]
    income = []
    for key in sorted(months):
        income.append(months[key])

    # דוח 3: תפוסה לפי מועד קבוע, רק אימונים שכבר התקיימו (לפני היום)
    # LEFT JOIN כדי שגם אימון בלי אף נרשם ייספר, ורק הרשמות פעילות נספרות
    occupancy = db.query("SELECT fixed_slot.slot_type, fixed_slot.day_of_week, fixed_slot.start_time, "
                         "COUNT(DISTINCT training.training_id) AS held, "
                         "COUNT(registration.training_id) AS registrations "
                         "FROM fixed_slot "
                         "JOIN training ON training.slot_id = fixed_slot.slot_id "
                         "LEFT JOIN registration ON registration.training_id = training.training_id "
                         "AND registration.reg_status = 'active' "
                         "WHERE training.training_date < %s "
                         "GROUP BY fixed_slot.slot_id, fixed_slot.slot_type, fixed_slot.day_of_week, fixed_slot.start_time "
                         "ORDER BY COUNT(registration.training_id) / COUNT(DISTINCT training.training_id) DESC",
                         (today,))
    for row in occupancy:
        row["average"] = round(row["registrations"] / row["held"], 1)

    # דוח 4: הרשמות וביטולים לפי חודש האימון, רק אימונים שכבר התקיימו
    # SQL סופר לכל יום אימון, ופייתון מחבר את הימים לחודשים
    days = db.query("SELECT training.training_date, "
                    "SUM(CASE WHEN registration.reg_status = 'active' THEN 1 ELSE 0 END) AS active, "
                    "SUM(CASE WHEN registration.reg_status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled "
                    "FROM registration "
                    "JOIN training ON registration.training_id = training.training_id "
                    "WHERE training.training_date < %s "
                    "GROUP BY training.training_date",
                    (today,))
    by_month = {}
    for row in days:
        key = (row["training_date"].year, row["training_date"].month)
        if key not in by_month:
            by_month[key] = {"year": key[0], "month": key[1], "active": 0, "cancelled": 0}
        by_month[key]["active"] = by_month[key]["active"] + row["active"]
        by_month[key]["cancelled"] = by_month[key]["cancelled"] + row["cancelled"]
    registrations = []
    for key in sorted(by_month):
        registrations.append(by_month[key])

    return render_template("reports.html", summary=summary, income=income, occupancy=occupancy,
                           registrations=registrations)


if __name__ == '__main__':
    app.run(host='127.0.0.1')
