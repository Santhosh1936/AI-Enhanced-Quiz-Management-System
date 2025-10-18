# app.py
from flask import Flask, render_template, request, redirect, session, url_for, flash, jsonify
import mysql.connector
import json
import random
import hashlib
import os
from openai import OpenAI
from flask import make_response
import csv

# --------------------
# Config
# --------------------
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")  # replace in production

# OpenAI key from env
OPENAI_KEY = os.getenv("openai_apis")  # recommended name
if not OPENAI_KEY:
    print("[WARN] OPENAI_API_KEY not set. AI generation will fail.")
client = OpenAI(api_key=OPENAI_KEY) if OPENAI_KEY else None

# MySQL connection config - update env or keep here for local dev
MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "Santhosh@1936")
MYSQL_DB = os.getenv("MYSQL_DB", "quiz_app")

db = mysql.connector.connect(
    host=MYSQL_HOST,
    user=MYSQL_USER,
    password=MYSQL_PASSWORD,
    database=MYSQL_DB,
    autocommit=False
)
cursor = db.cursor(dictionary=True)

# --------------------
# Helpers
# --------------------
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def get_now():
    from datetime import datetime
    return datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')

def generate_quiz_id():
    # ensure unique 8-char id like quiz1234 or quizAB12
    for _ in range(10):
        candidate = "quiz" + str(random.randint(1000, 9999))
        cursor.execute("SELECT 1 FROM quizzes WHERE id=%s", (candidate,))
        if not cursor.fetchone():
            return candidate
    # fallback with random hex
    return "quiz" + os.urandom(3).hex()

def shuffle_questions(questions):
    """
    Shuffle options for each question and preserve the correct answer mapping.
    Input: questions = [{"question":..., "options":["A. ...","B. ..."], "answer":"B. ..."}, ...]
    Returns: shuffled list with options rewritten and answer updated to the new option string (e.g. "C. ...")
    """
    shuffled = []
    for q in questions:
        # extract plain option texts (without "X. ")
        option_texts = [opt.split(". ", 1)[1] if ". " in opt else opt for opt in q["options"]]
        # shuffle them
        random.shuffle(option_texts)
        letters = ["A", "B", "C", "D"]
        shuffled_options = [f"{letters[i]}. {text}" for i, text in enumerate(option_texts)]
        # determine new answer by matching the text part
        correct_text = q["answer"].split(". ", 1)[1] if ". " in q["answer"] else q["answer"]
        new_answer = None
        for opt in shuffled_options:
            if opt.split(". ", 1)[1].strip() == correct_text.strip():
                new_answer = opt
                break
        if not new_answer:
            # fallback - first option
            new_answer = shuffled_options[0]
        shuffled.append({
            "question": q["question"],
            "options": shuffled_options,
            "answer": new_answer
        })
    random.shuffle(shuffled)
    return shuffled

def generate_questions_ai(topic, level, num_questions):
    """
    Call OpenAI to generate questions in strict JSON.
    Returns list of question dicts or empty list on failure.
    """
    if not client:
        return []

    prompt = f"""
Generate {num_questions} {level}-level multiple-choice questions on {topic}.
Each question must have:
- question text
- 4 options (A, B, C, D)
- correct answer
Return strictly as JSON list like:
[
  {{
    "question": "Question text",
    "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
    "answer": "B. ..."
  }}
]
Do not add any explanations or extra text.
"""
    try:
        # using chat.completions.create per your earlier code
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        content = response.choices[0].message.content.strip()
        # strip code fences if present
        if content.startswith("```"):
            content = "\n".join(content.split("\n")[1:])
            if content.endswith("```"):
                content = "\n".join(content.split("\n")[:-1])
            content = content.strip()
        questions = json.loads(content)
        # Basic validation
        if not isinstance(questions, list):
            return []
        return questions
    except Exception as e:
        print("AI Generation Error:", e)
        try:
            print("Raw AI output:", content)
        except Exception:
            pass
        return []

# --------------------
# Routes
# --------------------
@app.route("/")
def index():
    if "username" in session:
        if session["role"] == "teacher":
            return redirect(url_for("teacher_dashboard"))
        else:
            return redirect(url_for("student_dashboard"))
    # If not logged in → show welcome page
    return render_template("index.html")


# Registration
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "student")
        if not username or not password or role not in ("teacher", "student"):
            flash("Please provide username, password and valid role.", "danger")
            return redirect(url_for("register"))
        cursor.execute("SELECT 1 FROM users WHERE username=%s", (username,))
        if cursor.fetchone():
            flash("Username already exists!", "danger")
            return redirect(url_for("register"))
        hashed = hash_password(password)
        cursor.execute("INSERT INTO users (username, password, role) VALUES (%s, %s, %s)", (username, hashed, role))
        db.commit()
        flash("Registered successfully! Please login.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")

# Login
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Provide username and password", "danger")
            return redirect(url_for("login"))

        hashed = hash_password(password)

        # Check if user exists at all
        cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
        existing_user = cursor.fetchone()

        if not existing_user:
            flash("No account found for this username. Please register.", "warning")
            return redirect(url_for("register"))

        # If exists, verify password
        cursor.execute("SELECT * FROM users WHERE username=%s AND password=%s", (username, hashed))
        user = cursor.fetchone()
        if not user:
            flash("Invalid password. Try again.", "danger")
            return redirect(url_for("login"))

        # Successful login
        session["username"] = user["username"]
        session["role"] = user["role"]
        flash(f"Welcome, {user['username']}!", "success")

        return redirect(url_for("teacher_dashboard") if user["role"] == "teacher" else url_for("student_dashboard"))

    return render_template("login.html")


# Logout
@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully", "success")
    return redirect(url_for("login"))

# Teacher dashboard - list quizzes created by this teacher
@app.route("/teacher")
def teacher_dashboard():
    if "username" not in session or session.get("role") != "teacher":
        flash("Please login as teacher", "danger")
        return redirect(url_for("login"))

    username = session["username"]
    cursor.execute("SELECT id, topic, level, leaderboard_visible FROM quizzes WHERE created_by=%s", (username,))
    quizzes = cursor.fetchall()
    return render_template("teacher_dashboard.html", quizzes=quizzes)


# Create quiz - supports AI generation or manual questions
@app.route("/create_quiz", methods=["GET", "POST"])
def create_quiz_route():
    if "username" not in session or session.get("role") != "teacher":
        flash("Unauthorized access", "danger")
        return redirect(url_for("login"))

    if request.method == "POST":
        quiz_id = generate_quiz_id()  # auto-generate unique quiz id
        topic = request.form.get("topic")
        level = request.form.get("level")
        num_questions = int(request.form.get("num_questions", 5))  # default 5

        # Leaderboard visibility checkbox
        leaderboard_visible = 1 if request.form.get("leaderboard_visible") else 0

        # ✅ Use AI to generate questions
        questions = generate_questions_ai(topic, level, num_questions)

        if not questions:
            flash("Failed to generate questions. Try again.", "danger")
            return redirect(url_for("create_quiz_route"))

        # ✅ Save quiz to DB including leaderboard visibility
        leaderboard_visible = 1 if request.form.get("leaderboard_visible") else 0

        cursor.execute(
         "INSERT INTO quizzes (id, topic, level, questions, created_by, leaderboard_visible) VALUES (%s,%s,%s,%s,%s,%s)",
             (quiz_id, topic, level, json.dumps(questions), session["username"], leaderboard_visible)
       )

        db.commit()

        flash(f"Quiz generated successfully! Quiz ID: {quiz_id}", "success")
        return redirect(url_for("teacher_dashboard"))

    return render_template("create_quiz.html")



# Student dashboard - list all quizzes (teachers can scope if needed)
@app.route("/student")
def student_dashboard():
    if "username" not in session or session.get("role") != "student":
        flash("Please login as student", "danger")
        return redirect(url_for("login"))

    username = session["username"]
    cursor.execute("""
        SELECT q.id, q.topic, q.level, q.created_by, q.leaderboard_visible,
               r.score, r.total
        FROM quizzes q
        LEFT JOIN results r ON q.id = r.quiz_id AND r.student = %s
    """, (username,))
    quizzes = cursor.fetchall()

    return render_template("student_dashboard.html", quizzes=quizzes)

# Take quiz (student)
@app.route("/take_quiz/<quiz_id>", methods=["GET", "POST"])
def take_quiz_route(quiz_id):
    if "username" not in session or session.get("role") != "student":
        flash("Please login as student", "danger")
        return redirect(url_for("login"))

    cursor.execute("SELECT * FROM quizzes WHERE id=%s", (quiz_id,))
    quiz = cursor.fetchone()
    if not quiz:
        flash("Quiz not found", "danger")
        return redirect(url_for("student_dashboard"))

    try:
        questions_raw = json.loads(quiz["questions"]) if isinstance(quiz["questions"], str) else quiz["questions"]
    except Exception:
        flash("Quiz data malformed", "danger")
        return redirect(url_for("student_dashboard"))

    if request.method == "POST":
        shuffled_json = request.form.get("shuffled_questions")
        if shuffled_json:
            try:
                displayed_questions = json.loads(shuffled_json)
            except Exception:
                displayed_questions = questions_raw
        else:
            displayed_questions = questions_raw

        # Record attempt (start_time already in DB, set end_time after grading)
        try:
            # create attempt row
            cursor.execute(
                "INSERT INTO attempts (quiz_id, student, start_time, status) VALUES (%s,%s,%s,%s)",
                (quiz_id, session["username"], get_now(), 'submitted')
            )
            attempt_id = cursor.lastrowid

            total_auto_score = 0
            total_questions = len(displayed_questions)

            # Insert one answer row per question; auto-grade MCQs
            for i, q in enumerate(displayed_questions):
                selected = request.form.get(f"question_{i}", None)  # e.g. "A. Option text"
                # Distinguish between mcq and subjective by presence of 'options'
                if q.get("options"):
                    # multiple choice - auto-grade
                    is_correct = 0
                    awarded = None
                    if selected and q["answer"].startswith(selected):
                        is_correct = 1
                        awarded = 1.0  # you can use question-level max score later
                        total_auto_score += float(awarded)
                    # store selected and auto grade
                    cursor.execute(
                        "INSERT INTO answers (attempt_id, question_index, selected_option, awarded_score, is_auto_graded) "
                        "VALUES (%s,%s,%s,%s,%s)",
                        (attempt_id, i, selected, awarded, 1 if awarded is not None else 0)
                    )
                else:
                    # subjective answer text
                    text_ans = request.form.get(f"question_{i}_text", None)
                    cursor.execute(
                        "INSERT INTO answers (attempt_id, question_index, text_answer) VALUES (%s,%s,%s)",
                        (attempt_id, i, text_ans)
                    )

            # compute a provisional total_score considering only auto-graded answers
            cursor.execute("UPDATE attempts SET total_score=%s, end_time=%s WHERE id=%s",
                           (total_auto_score, get_now(), attempt_id))
            db.commit()
        except Exception as err:
            db.rollback()
            flash(f"Error saving attempt: {err}", "danger")
            return redirect(url_for("student_dashboard"))

        # Redirect to result page that shows provisional total (and states "pending manual grading")
        return redirect(url_for("quiz_result", quiz_id=quiz_id, attempt_id=attempt_id))
    # On GET: shuffle copy for display
    # questions = shuffle_questions(questions_raw)
    # return render_template("take_quiz.html", quiz=quiz, questions=questions)
@app.route("/quiz_result/<quiz_id>")
def quiz_result(quiz_id):
    attempt_id = request.args.get("attempt_id")
    if not attempt_id:
        flash("Attempt id required to show results.", "danger")
        return redirect(url_for("student_dashboard"))
    cursor.execute("SELECT * FROM attempts WHERE id=%s AND student=%s", (attempt_id, session.get("username")))
    attempt = cursor.fetchone()
    cursor.execute("SELECT * FROM answers WHERE attempt_id=%s ORDER BY question_index", (attempt_id,))
    answers = cursor.fetchall()
    return render_template("quiz_result.html", quiz_id=quiz_id, attempt=attempt, answers=answers)


# Leaderboard per quiz (accessible to teacher and students)
@app.route("/leaderboard/<quiz_id>")
def leaderboard(quiz_id):
    if "username" not in session:
        flash("Please login first", "danger")
        return redirect(url_for("login"))

    cursor.execute("SELECT * FROM quizzes WHERE id=%s", (quiz_id,))
    quiz = cursor.fetchone()
    if not quiz:
        flash("Quiz not found", "danger")
        return redirect(url_for("student_dashboard"))

    # Restrict visibility
    if session.get("role") == "student":
        cursor.execute("SELECT * FROM results WHERE student=%s AND quiz_id=%s", (session["username"], quiz_id))
        attempted = cursor.fetchone()
        if not attempted or not quiz["leaderboard_visible"]:
            flash("Leaderboard not accessible.", "warning")
            return redirect(url_for("student_dashboard"))

    return render_template("leaderboard.html", quiz=quiz)


# ✅ JSON endpoint for AJAX auto-refresh
@app.route("/leaderboard_data/<quiz_id>")
def leaderboard_data(quiz_id):
    cursor.execute("SELECT student, total_score FROM attempts WHERE quiz_id=%s AND status='graded' ORDER BY total_score DESC", (quiz_id,))
    leaderboard = cursor.fetchall()

    if not leaderboard:
        return jsonify({
            "participants": 0,
            "average": 0,
            "highest": 0,
            "rows": []
        })

    total_scores = sum(row["score"] for row in leaderboard)
    avg_score = total_scores / len(leaderboard)
    highest_score = max(row["score"] for row in leaderboard)

    return jsonify({
        "participants": len(leaderboard),
        "average": round(avg_score, 2),
        "highest": highest_score,
        "total": leaderboard[0]["total"],
        "rows": leaderboard
    })



# Teacher view results across their quizzes
@app.route("/teacher/results")
def teacher_results():
    if "username" not in session or session.get("role") != "teacher":
        flash("Please login as teacher", "danger")
        return redirect(url_for("login"))
    username = session.get("username")
    cursor.execute(
        "SELECT r.student, r.quiz_id, r.score, r.total, q.topic "
        "FROM results r JOIN quizzes q ON r.quiz_id = q.id "
        "WHERE q.created_by = %s ORDER BY q.id, r.student",
        (username,)
    )
    res = cursor.fetchall()
    return render_template("teacher_results.html", results=res)

# list submissions for a quiz (teacher)
@app.route("/teacher/quiz/<quiz_id>/submissions")
def teacher_quiz_submissions(quiz_id):
    if "username" not in session or session.get("role") != "teacher":
        flash("Please login as teacher", "danger")
        return redirect(url_for("login"))
    # only for quizzes created by this teacher
    cursor.execute("SELECT * FROM quizzes WHERE id=%s AND created_by=%s", (quiz_id, session["username"]))
    quiz = cursor.fetchone()
    if not quiz:
        flash("Quiz not found or unauthorized", "danger")
        return redirect(url_for("teacher_dashboard"))
    cursor.execute("SELECT * FROM attempts WHERE quiz_id=%s ORDER BY start_time DESC", (quiz_id,))
    attempts = cursor.fetchall()
    return render_template("teacher_submissions.html", quiz=quiz, attempts=attempts)

# teacher view attempt detail
@app.route("/teacher/attempt/<int:attempt_id>")
def teacher_view_attempt(attempt_id):
    if "username" not in session or session.get("role") != "teacher":
        flash("Please login as teacher", "danger")
        return redirect(url_for("login"))
    cursor.execute("SELECT a.*, q.topic FROM attempts a JOIN quizzes q ON a.quiz_id=q.id WHERE a.id=%s AND q.created_by=%s", (attempt_id, session["username"]))
    attempt = cursor.fetchone()
    if not attempt:
        flash("Attempt not found or unauthorized", "danger")
        return redirect(url_for("teacher_dashboard"))
    cursor.execute("SELECT * FROM answers WHERE attempt_id=%s ORDER BY question_index", (attempt_id,))
    answers = cursor.fetchall()
    # also get raw quiz JSON so we can display question text/options
    cursor.execute("SELECT questions FROM quizzes WHERE id=%s", (attempt["quiz_id"],))
    quiz = cursor.fetchone()
    try:
        quiz_questions = json.loads(quiz["questions"]) if isinstance(quiz["questions"], str) else quiz["questions"]
    except Exception:
        quiz_questions = []
    return render_template("teacher_attempt_detail.html", attempt=attempt, answers=answers, quiz_questions=quiz_questions)

# AJAX endpoint to grade a single answer
@app.route("/teacher/answer/<int:answer_id>/grade", methods=["POST"])
def teacher_grade_answer(answer_id):
    if "username" not in session or session.get("role") != "teacher":
        return jsonify({"error":"Unauthorized"}), 403
    try:
        awarded = request.form.get("awarded_score")
        feedback = request.form.get("teacher_feedback", "")
        if awarded is None:
            return jsonify({"error":"awarded_score required"}), 400
        awarded_f = float(awarded)
        cursor.execute("UPDATE answers SET awarded_score=%s, teacher_feedback=%s, reviewed_by=%s, reviewed_at=%s WHERE id=%s",
                       (awarded_f, feedback, session["username"], get_now(), answer_id))
        db.commit()
        return jsonify({"ok": True, "awarded": awarded_f})
    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500

# finalize grading for an attempt
@app.route("/teacher/attempt/<int:attempt_id>/finalize", methods=["POST"])
def teacher_finalize_attempt(attempt_id):
    if "username" not in session or session.get("role") != "teacher":
        flash("Please login as teacher", "danger"); return redirect(url_for("login"))
    # verify teacher owns the quiz
    cursor.execute("SELECT a.*, q.created_by FROM attempts a JOIN quizzes q ON a.quiz_id=q.id WHERE a.id=%s", (attempt_id,))
    attempt = cursor.fetchone()
    if not attempt or attempt["created_by"] != session["username"]:
        flash("Not authorized or attempt not found", "danger")
        return redirect(url_for("teacher_dashboard"))
    # compute sum of awarded scores
    cursor.execute("SELECT SUM(COALESCE(awarded_score,0)) AS total FROM answers WHERE attempt_id=%s", (attempt_id,))
    total_row = cursor.fetchone()
    total = total_row["total"] if total_row else 0
    cursor.execute("UPDATE attempts SET total_score=%s, status=%s, graded_by=%s, graded_at=%s WHERE id=%s",
                   (total, "graded", session["username"], get_now(), attempt_id))
    db.commit()
    flash("Attempt finalized and graded.", "success")
    return redirect(url_for("teacher_view_attempt", attempt_id=attempt_id))

# export attempts for a quiz as CSV
@app.route("/teacher/quiz/<quiz_id>/export_csv")
def teacher_export_csv(quiz_id):
    if "username" not in session or session.get("role") != "teacher":
        flash("Please login as teacher", "danger")
        return redirect(url_for("login"))
    cursor.execute("SELECT * FROM quizzes WHERE id=%s AND created_by=%s", (quiz_id, session["username"]))
    if not cursor.fetchone():
        flash("Quiz not found or unauthorized", "danger")
        return redirect(url_for("teacher_dashboard"))
    cursor.execute("SELECT a.id, a.student, a.start_time, a.end_time, a.total_score, a.status FROM attempts a WHERE a.quiz_id=%s", (quiz_id,))
    attempts = cursor.fetchall()

    # Create CSV
    si = []
    headers = ["attempt_id","student","start_time","end_time","total_score","status"]
    si.append(",".join(headers))
    for r in attempts:
        row = [str(r.get(h, "")) for h in headers]
        si.append(",".join(row))
    csv_data = "\n".join(si)
    resp = make_response(csv_data)
    resp.headers["Content-Disposition"] = f"attachment; filename=quiz_{quiz_id}_attempts.csv"
    resp.headers["Content-Type"] = "text/csv"
    return resp

@app.route("/toggle_leaderboard_visibility/<quiz_id>", methods=["POST"])
def toggle_leaderboard_visibility(quiz_id):
    if "username" not in session or session.get("role") != "teacher":
        return jsonify({"error": "Unauthorized"}), 403

    data = request.get_json()
    visible = data.get("visible", 0)

    try:
        cursor.execute(
            "UPDATE quizzes SET leaderboard_visible = %s WHERE id = %s AND created_by = %s",
            (visible, quiz_id, session["username"]),
        )
        db.commit()
        return jsonify({"success": True})
    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500

# Run app
if __name__ == "__main__":
    app.run(debug=True)
