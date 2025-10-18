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
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key") # replace in production

# OpenAI key from env
OPENAI_KEY = os.getenv("openai_apis") # recommended name
if not OPENAI_KEY:
    print("[WARN] OPENAI_API_KEY not set. AI generation will fail.")
client = OpenAI(api_key=OPENAI_KEY) if OPENAI_KEY else None

# MySQL connection config - update env or keep here for local dev
MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "Santhosh@1936")
MYSQL_DB = os.getenv("MYSQL_DB", "quiz1")

# Robust connection handling is required here, though kept simple for focus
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
    """Hashes the input password using SHA-256."""
    return hashlib.sha256(password.encode()).hexdigest()

def get_now():
    """Returns current UTC time in MySQL format."""
    from datetime import datetime
    return datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')

def generate_quiz_id():
    """Generates a unique 8-character quiz ID (e.g., quiz1234)."""
    for _ in range(10):
        candidate = "quiz" + str(random.randint(1000, 9999))
        cursor.execute("SELECT 1 FROM quizzes WHERE id=%s", (candidate,))
        if not cursor.fetchone():
            return candidate
    # fallback with random hex
    return "quiz" + os.urandom(3).hex()

def shuffle_questions(questions):
    """
    Shuffles options for each question, preserving the correct answer mapping,
    and then shuffles the order of questions.
    """
    shuffled = []
    for q in questions:
        # Check if q is a dictionary before accessing keys
        if not isinstance(q, dict):
            continue 

        # Only process questions with options (MCQ)
        if q.get("options") and isinstance(q["options"], list):
            # extract plain option texts (without "X. ")
            option_texts = [opt.split(". ", 1)[1].strip() if ". " in opt else opt.strip() for opt in q["options"]]
            # shuffle them
            random.shuffle(option_texts)
            letters = ["A", "B", "C", "D"]
            shuffled_options = [f"{letters[i]}. {text}" for i, text in enumerate(option_texts)]
            
            # determine new answer by matching the text part
            correct_text = q["answer"].split(". ", 1)[1].strip() if ". " in q["answer"] else q["answer"].strip()
            new_answer = None
            for opt in shuffled_options:
                if opt.split(". ", 1)[1].strip() == correct_text:
                    new_answer = opt
                    break
            
            # Fallback ensures an answer is always recorded
            if not new_answer:
                new_answer = shuffled_options[0]

            shuffled.append({
                "question": q["question"],
                "options": shuffled_options,
                "answer": new_answer
            })
        else:
            # Keep subjective questions as is (they are still added to the final shuffled list)
            shuffled.append(q)

    random.shuffle(shuffled)
    return shuffled

def generate_questions_ai(topic, level, num_questions):
    """Call OpenAI to generate questions in strict JSON."""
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
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        content = response.choices[0].message.content.strip()
        # strip markdown code fences if present
        if content.startswith("```"):
            content = "\n".join(content.split("\n")[1:])
            if content.endswith("```"):
                content = "\n".join(content.split("\n")[:-1])
            content = content.strip()
        
        questions = json.loads(content)
        
        # Basic validation: ensure it's a list
        if not isinstance(questions, list):
            return []
        return questions
    except Exception as e:
        print("AI Generation Error:", e)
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
    # Include the new allow_retakes column
    cursor.execute("SELECT id, topic, level, leaderboard_visible, created_by, allow_retakes FROM quizzes WHERE created_by=%s", (username,))
    quizzes = cursor.fetchall()
    return render_template("teacher_dashboard.html", quizzes=quizzes)


# Create quiz - supports AI generation or manual questions
@app.route("/create_quiz", methods=["GET", "POST"])
def create_quiz_route():
    if "username" not in session or session.get("role") != "teacher":
        flash("Unauthorized access", "danger")
        return redirect(url_for("login"))

    if request.method == "POST":
        quiz_id = generate_quiz_id() # auto-generate unique quiz id
        topic = request.form.get("topic")
        level = request.form.get("level")
        num_questions = int(request.form.get("num_questions", 5)) # default 5

        leaderboard_visible = 1 if request.form.get("leaderboard_visible") else 0
        allow_retakes = 1 if request.form.get("allow_retakes") else 0 # NEW: Handle retake control

        # ✅ Use AI to generate questions
        questions = generate_questions_ai(topic, level, num_questions)

        if not questions:
            flash("Failed to generate questions. Try again.", "danger")
            return redirect(url_for("create_quiz_route"))

        # ✅ Save quiz to DB including visibility and retakes
        cursor.execute(
            "INSERT INTO quizzes (id, topic, level, questions, created_by, leaderboard_visible, allow_retakes) VALUES (%s,%s,%s,%s,%s,%s, %s)",
                (quiz_id, topic, level, json.dumps(questions), session["username"], leaderboard_visible, allow_retakes)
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
        SELECT q.id, q.topic, q.level, q.created_by, q.leaderboard_visible, q.allow_retakes,
               r.score, r.total,
               (SELECT MAX(id) FROM attempts a WHERE a.quiz_id = q.id AND a.student = %s) AS latest_attempt_id
        FROM quizzes q
        LEFT JOIN results r ON q.id = r.quiz_id AND r.student = %s
    """, (username, username)) # IMPORTANT: Pass username twice for both subquery and join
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

    # Load and validate questions_raw from DB
    questions_raw = []
    try:
        if isinstance(quiz["questions"], str):
            questions_raw = json.loads(quiz["questions"])
        elif isinstance(quiz["questions"], list):
            questions_raw = quiz["questions"]
        
        # Ensure questions_raw is a list of dictionaries before proceeding
        if not isinstance(questions_raw, list) or not all(isinstance(q, dict) for q in questions_raw):
             raise ValueError("Questions field is not a list of dictionaries.")

    except Exception:
        flash("Quiz data malformed in database", "danger")
        return redirect(url_for("student_dashboard"))

    if request.method == "POST":
        shuffled_json = request.form.get("shuffled_questions")
        displayed_questions = []

        # CRITICAL FIX ZONE: Robustly parse the displayed questions from the hidden field
        if shuffled_json:
            try:
                parsed_questions = json.loads(shuffled_json)
                if isinstance(parsed_questions, list) and all(isinstance(q, dict) for q in parsed_questions):
                    displayed_questions = parsed_questions
                else:
                    displayed_questions = questions_raw
            except Exception:
                displayed_questions = questions_raw
        else:
            displayed_questions = questions_raw
            
        # Final safety check before iterating
        if not displayed_questions:
             flash("Could not retrieve question structure for grading.", "danger")
             return redirect(url_for("student_dashboard"))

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
                selected = request.form.get(f"question_{i}", None) # e.g. "A. Option text"
                
                # Distinguish between mcq and subjective by presence of 'options' key
                if q.get("options"):
                    # multiple choice - auto-grade
                    awarded = None
                    
                    # ✅ ROBUST AUTO-GRADING FIX: Comparing stripped full option text
                    if selected and selected.strip() == q["answer"].strip():
                        awarded = 1.0 # Assume 1 point per MCQ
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
            
            # If the quiz is entirely MCQ, finalize the grade immediately (NEW LOGIC)
            is_fully_mcq = all(q.get("options") for q in displayed_questions)
            
            if is_fully_mcq:
                cursor.execute("UPDATE attempts SET status='graded' WHERE id=%s", (attempt_id,))
                # Also save the score to the results table for student dashboard display
                cursor.execute("""
                    REPLACE INTO results (student, quiz_id, score, total)
                    VALUES (%s, %s, %s, %s)
                """, (session["username"], quiz_id, total_auto_score, total_questions))
                
            db.commit()
            
        except Exception as err:
            db.rollback()
            flash(f"Error saving attempt: {err}", "danger")
            return redirect(url_for("student_dashboard"))

        # Redirect to result page that shows provisional total (and states "pending manual grading")
        return redirect(url_for("quiz_result", quiz_id=quiz_id, attempt_id=attempt_id))
    
    # On GET: shuffle copy for display (UNCOMMENTED FIX)
    questions = shuffle_questions(questions_raw)
    return render_template("take_quiz.html", quiz=quiz, questions=questions, 
                           shuffled_questions_json=json.dumps(questions)) # Pass JSON for hidden field


# NEW ROUTE: Student Review Attempt Detail
@app.route("/review_attempt/<int:attempt_id>")
def review_attempt(attempt_id):
    if session.get("role") != "student":
        flash("Unauthorized access.", "danger")
        return redirect(url_for("login"))

    # 1. Fetch the specific attempt details
    cursor.execute("SELECT * FROM attempts WHERE id=%s AND student=%s", (attempt_id, session.get("username")))
    attempt = cursor.fetchone()
    if not attempt:
        flash("Attempt not found or unauthorized.", "danger")
        return redirect(url_for("student_dashboard"))

    # 2. Fetch all answers associated with this attempt
    cursor.execute("SELECT * FROM answers WHERE attempt_id=%s ORDER BY question_index", (attempt_id,))
    answers = cursor.fetchall()

    # 3. Fetch the original quiz JSON containing questions and correct answers
    cursor.execute("SELECT questions FROM quizzes WHERE id=%s", (attempt["quiz_id"],))
    quiz = cursor.fetchone()
    try:
        # Deserialize the JSON blob
        quiz_questions = json.loads(quiz["questions"]) if isinstance(quiz["questions"], str) else quiz["questions"]
    except Exception:
        quiz_questions = []
        flash("Original quiz data malformed.", "danger")
        
    return render_template("review_attempt.html", attempt=attempt, answers=answers, quiz_questions=quiz_questions)


@app.route("/quiz_result/<quiz_id>")
def quiz_result(quiz_id):
    attempt_id = request.args.get("attempt_id")
    if not attempt_id:
        flash("Attempt id required to show results.", "danger")
        return redirect(url_for("student_dashboard"))
    
    # Ensure quiz exists to get total question count
    cursor.execute("SELECT questions FROM quizzes WHERE id=%s", (quiz_id,))
    quiz = cursor.fetchone()
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("student_dashboard"))

    try:
        q_data = json.loads(quiz["questions"]) if isinstance(quiz["questions"], str) else quiz["questions"]
        total_questions = len(q_data)
    except Exception:
        total_questions = 0

    cursor.execute("SELECT * FROM attempts WHERE id=%s AND student=%s", (attempt_id, session.get("username")))
    attempt = cursor.fetchone()
    
    # Fetch answers (optional, for detailed review)
    cursor.execute("SELECT * FROM answers WHERE attempt_id=%s ORDER BY question_index", (attempt_id,))
    answers = cursor.fetchall()

    # Pass the score and total count to the template
    return render_template("quiz_result.html", 
                           quiz_id=quiz_id, 
                           attempt=attempt, 
                           answers=answers,
                           score=attempt["total_score"], 
                           total=total_questions) 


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
        # Check if the student has a final score in the results table
        cursor.execute("SELECT 1 FROM results WHERE student=%s AND quiz_id=%s", (session["username"], quiz_id))
        attempted = cursor.fetchone()
        
        if not attempted or not quiz["leaderboard_visible"]:
            flash("Leaderboard not accessible.", "warning")
            return redirect(url_for("student_dashboard"))

    return render_template("leaderboard.html", quiz=quiz)


# ✅ JSON endpoint for AJAX auto-refresh
@app.route("/leaderboard_data/<quiz_id>")
def leaderboard_data(quiz_id):
    # Fetch data only from the finalized 'results' table
    cursor.execute("SELECT student, score, total FROM results WHERE quiz_id=%s ORDER BY score DESC", (quiz_id,))
    leaderboard_data = cursor.fetchall()
    
    if not leaderboard_data:
        return jsonify({
            "participants": 0,
            "average": 0,
            "highest": 0,
            "total": 0,
            "rows": []
        })

    # Ensure scores and total are numeric for calculation
    for row in leaderboard_data:
        row["score"] = float(row.get("score", 0))
        row["total"] = int(row.get("total", 0))
    
    total_scores = sum(row["score"] for row in leaderboard_data)
    avg_score = total_scores / len(leaderboard_data)
    highest_score = max(row["score"] for row in leaderboard_data)
    
    # Assuming 'total' is consistent across all results for this quiz
    quiz_total = leaderboard_data[0].get("total", 0) 

    return jsonify({
        "participants": len(leaderboard_data),
        "average": round(avg_score, 2),
        "highest": highest_score,
        "total": quiz_total,
        "rows": leaderboard_data
    })


# Teacher view results across their quizzes
@app.route("/teacher/results")
def teacher_results():
    if "username" not in session or session.get("role") != "teacher":
        flash("Please login as teacher", "danger")
        return redirect(url_for("login"))
    username = session.get("username")
    cursor.execute(
        # The query uses the 'results' table which stores the final score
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
    cursor.execute("SELECT a.*, q.topic, q.created_by FROM attempts a JOIN quizzes q ON a.quiz_id=q.id WHERE a.id=%s AND q.created_by=%s", (attempt_id, session["username"]))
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
    
    # 1. verify teacher owns the quiz and fetch attempt data
    cursor.execute("SELECT a.*, q.created_by, q.questions FROM attempts a JOIN quizzes q ON a.quiz_id=q.id WHERE a.id=%s", (attempt_id,))
    attempt = cursor.fetchone()
    if not attempt or attempt["created_by"] != session["username"]:
        flash("Not authorized or attempt not found", "danger")
        return redirect(url_for("teacher_dashboard"))

    # 2. compute sum of awarded scores
    cursor.execute("SELECT SUM(COALESCE(awarded_score,0)) AS total FROM answers WHERE attempt_id=%s", (attempt_id,))
    total_row = cursor.fetchone()
    total = total_row["total"] if total_row and total_row["total"] is not None else 0

    # 3. get total question count
    try:
        q_data = json.loads(attempt["questions"]) if isinstance(attempt["questions"], str) else attempt["questions"]
        total_questions = len(q_data)
    except Exception:
        total_questions = 0

    # 4. update attempt status and final score
    cursor.execute("UPDATE attempts SET total_score=%s, status=%s, graded_by=%s, graded_at=%s WHERE id=%s",
                    (total, "graded", session["username"], get_now(), attempt_id))

    # 5. WRITE TO RESULTS TABLE (CRITICAL FIX FOR DASHBOARD/LEADERBOARD)
    cursor.execute("""
        REPLACE INTO results (student, quiz_id, score, total)
        VALUES (%s, %s, %s, %s)
    """, (attempt["student"], attempt["quiz_id"], total, total_questions))
    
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

# NEW ROUTE: Generalized toggle for leaderboard and retakes
@app.route("/toggle_quiz_setting/<quiz_id>", methods=["POST"])
def toggle_quiz_setting(quiz_id):
    if "username" not in session or session.get("role") != "teacher":
        return jsonify({"error": "Unauthorized"}), 403

    data = request.get_json()
    
    # Robust check for data presence
    if not data:
        return jsonify({"error": "No data received in request."}), 400

    setting_name = data.get("setting")
    value = data.get("value")

    if setting_name not in ("leaderboard_visible", "allow_retakes"):
        return jsonify({"error": f"Invalid setting name: {setting_name}"}), 400

    try:
        # Construct dynamic SQL update
        sql = f"UPDATE quizzes SET {setting_name} = %s WHERE id = %s AND created_by = %s"
        cursor.execute(sql, (value, quiz_id, session["username"]))
        db.commit()
        return jsonify({"success": True, "setting": setting_name, "value": value})
    except Exception as e:
        db.rollback()
        return jsonify({"error": f"Database error: {str(e)}"}), 500


# Fallback/Old Route removed: @app.route("/toggle_leaderboard_visibility/<quiz_id>", methods=["POST"])

# Run app
if __name__ == "__main__":
    app.run(debug=True)