import json
import random
import hashlib
import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from openai import OpenAI
import mysql.connector
import os

app = typer.Typer()
console = Console()

# =========================
# OpenAI Setup
# =========================
API_KEY = os.getenv("openai_api")
if not API_KEY:
    console.print("[red]⚠️ Set your OPENAI_API_KEY environment variable first.[/red]")
    raise typer.Exit()

client = OpenAI(api_key=API_KEY)

# =========================
# MySQL Setup
# =========================
db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="Santhosh@1936",
    database="quiz_app"
)
cursor = db.cursor(dictionary=True)

# =========================
# Helper Functions
# =========================
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def generate_quiz_id():
    return "quiz" + str(random.randint(1000, 9999))

def shuffle_questions(questions):
    shuffled = []
    for q in questions:
        opts = [o.split(". ", 1)[1] for o in q["options"]]
        random.shuffle(opts)
        letters = ["A", "B", "C", "D"]
        new_opts = [f"{letters[i]}. {opt}" for i, opt in enumerate(opts)]
        correct_text = q["answer"].split(". ", 1)[1]
        new_answer = next((o for o in new_opts if o.endswith(correct_text)), new_opts[0])
        shuffled.append({"question": q["question"], "options": new_opts, "answer": new_answer})
    random.shuffle(shuffled)
    return shuffled

# =========================
# User Functions
# =========================
def register_user():
    console.print("[bold cyan]Register New User[/bold cyan]")
    username = typer.prompt("Enter username").strip()
    password = typer.prompt("Enter password", hide_input=True)
    role = typer.prompt("Role (teacher/student)").strip().lower()

    cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
    if cursor.fetchone():
        console.print("[red]❌ Username already exists[/red]")
        return

    hashed = hash_password(password)
    cursor.execute(
        "INSERT INTO users (username, password, role) VALUES (%s, %s, %s)",
        (username, hashed, role)
    )
    db.commit()
    console.print(f"[green]✅ User '{username}' registered as {role}[/green]")

def login_user():
    console.print("[bold cyan]Login[/bold cyan]")
    username = typer.prompt("Username").strip()
    password = typer.prompt("Password", hide_input=True)
    hashed = hash_password(password)
    cursor.execute("SELECT * FROM users WHERE username=%s AND password=%s", (username, hashed))
    user = cursor.fetchone()
    if not user:
        console.print("[red]❌ Invalid username or password[/red]")
        return None
    console.print(f"[green]✅ Logged in as {user['role']} '{username}'[/green]")
    return user

# =========================
# AI Quiz Generation
# =========================
def generate_questions_ai(topic, level, num_questions):
    prompt = f"""
Generate {num_questions} {level}-level multiple-choice questions on {topic}.
Each question must have:
- question text
- 4 options (A, B, C, D)
- correct answer
Return strictly as JSON list:
[
  {{
    "question": "Question text",
    "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
    "answer": "B. ..."
  }}
]
Do not add any explanations or text outside JSON.
"""
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        content = response.choices[0].message.content.strip()
        if content.startswith("```"):
            content = "\n".join(content.split("\n")[1:])
            if content.endswith("```"):
                content = "\n".join(content.split("\n")[:-1])
            content = content.strip()
        questions = json.loads(content)
        return questions
    except Exception as e:
        console.print(f"[red]❌ AI generation failed: {e}[/red]")
        console.print(content if 'content' in locals() else "No response received")
        return []

# =========================
# Teacher Functions
# =========================
def create_quiz(teacher_username):
    topic = typer.prompt("Enter topic").strip()
    level = typer.prompt("Enter difficulty (beginner/intermediate/advanced)").strip()
    num_questions = typer.prompt("Number of questions", type=int)

    console.print("[yellow]⏳ Generating quiz...[/yellow]")
    questions = generate_questions_ai(topic, level, num_questions)
    if not questions:
        console.print("[red]❌ Could not create quiz[/red]")
        return

    quiz_id = generate_quiz_id()
    cursor.execute(
        "INSERT INTO quizzes (id, topic, level, questions, created_by) VALUES (%s, %s, %s, %s, %s)",
        (quiz_id, topic, level, json.dumps(questions), teacher_username)
    )
    db.commit()
    console.print(f"[green]✅ Quiz created! Quiz ID: {quiz_id}[/green]")

def view_results(teacher_username):
    cursor.execute(
        "SELECT r.student, r.quiz_id, r.score, r.total "
        "FROM results r JOIN quizzes q ON r.quiz_id = q.id "
        "WHERE q.created_by = %s", (teacher_username,)
    )
    res = cursor.fetchall()
    if not res:
        console.print("[yellow]No results for your quizzes yet[/yellow]")
        return

    table = Table(title=f"📊 Results for {teacher_username}'s Quizzes")
    table.add_column("Student", style="cyan")
    table.add_column("Quiz ID", style="magenta")
    table.add_column("Score", style="green")
    for r in res:
        table.add_row(r['student'], r['quiz_id'], f"{r['score']}/{r['total']}")
    console.print(table)

def view_leaderboard_for_teacher(teacher_username):
    # List quizzes by this teacher
    cursor.execute("SELECT id, topic FROM quizzes WHERE created_by=%s", (teacher_username,))
    quizzes = cursor.fetchall()
    if not quizzes:
        console.print("[yellow]No quizzes found for you[/yellow]")
        return
    console.print("[bold cyan]Your Quizzes:[/bold cyan]")
    for q in quizzes:
        console.print(f"{q['id']}: {q['topic']}")

    quiz_id = typer.prompt("Enter Quiz ID to see leaderboard").strip()
    cursor.execute("SELECT student, score, total FROM results WHERE quiz_id=%s ORDER BY score DESC", (quiz_id,))
    res = cursor.fetchall()
    if not res:
        console.print("[yellow]No leaderboard data yet for this quiz[/yellow]")
        return
    table = Table(title=f"🏆 Leaderboard for Quiz {quiz_id}")
    table.add_column("Student", style="cyan")
    table.add_column("Score", style="green")
    for r in res:
        table.add_row(r['student'], f"{r['score']}/{r['total']}")
    console.print(table)

# =========================
# Student Functions
# =========================
def take_quiz(user):
    username = user['username']
    quiz_id = typer.prompt("Enter Quiz ID").strip()

    cursor.execute("SELECT * FROM quizzes WHERE id=%s", (quiz_id,))
    quiz = cursor.fetchone()
    if not quiz:
        console.print("[red]❌ Quiz not found[/red]")
        return

    questions = shuffle_questions(json.loads(quiz['questions']))
    score = 0
    console.print(Panel.fit(f"📘 {quiz['topic']} ({quiz['level']}) Quiz", style="blue"))

    for i, q in enumerate(questions, 1):
        console.print(f"\n[bold]Q{i}: {q['question']}[/bold]")
        for o in q['options']:
            console.print(o)
        ans = typer.prompt("Your answer (A/B/C/D)").strip().upper()
        if ans and q['answer'].startswith(ans):
            score += 1
            console.print("[green]✅ Correct![/green]")
        else:
            console.print(f"[red]❌ Wrong. Correct: {q['answer']}[/red]")

    console.print(f"\n🏆 {username} scored {score}/{len(questions)}")
    cursor.execute(
        "REPLACE INTO results (student, quiz_id, score, total) VALUES (%s, %s, %s, %s)",
        (username, quiz_id, score, len(questions))
    )
    db.commit()

def view_leaderboard_for_student():
    quiz_id = typer.prompt("Enter Quiz ID to see leaderboard").strip()
    cursor.execute("SELECT student, score, total FROM results WHERE quiz_id=%s ORDER BY score DESC", (quiz_id,))
    res = cursor.fetchall()
    if not res:
        console.print("[yellow]No leaderboard data yet for this quiz[/yellow]")
        return
    table = Table(title=f"🏆 Leaderboard for Quiz {quiz_id}")
    table.add_column("Student", style="cyan")
    table.add_column("Score", style="green")
    for r in res:
        table.add_row(r['student'], f"{r['score']}/{r['total']}")
    console.print(table)

# =========================
# Dashboard Menu
# =========================
@app.command()
def dashboard():
    console.print("[bold magenta]Welcome to MySQL Quiz App[/bold magenta]")
    while True:
        console.print(Panel.fit(
            "[bold cyan]Main Menu[/bold cyan]\n\n"
            "1. 📝 Register User\n"
            "2. 🔑 Login\n"
            "3. ❌ Exit",
            style="purple"
        ))
        choice = typer.prompt("Choose option (1-3)").strip()
        if choice == "1":
            register_user()
        elif choice == "2":
            user = login_user()
            if not user:
                continue
            while True:
                if user['role'] == 'teacher':
                    console.print(Panel.fit(
                        "[bold cyan]Teacher Menu[/bold cyan]\n\n"
                        "1. 📝 Create Quiz\n"
                        "2. 📊 View Results\n"
                        "3. 🏆 Leaderboard\n"
                        "4. 🔙 Logout",
                        style="blue"
                    ))
                    opt = typer.prompt("Choose option (1-4)").strip()
                    if opt == "1":
                        create_quiz(user['username'])
                    elif opt == "2":
                        view_results(user['username'])
                    elif opt == "3":
                        view_leaderboard_for_teacher(user['username'])
                    elif opt == "4":
                        break
                    else:
                        console.print("[red]Invalid choice[/red]")
                else:  # student
                    console.print(Panel.fit(
                        "[bold cyan]Student Menu[/bold cyan]\n\n"
                        "1. 🎯 Take Quiz\n"
                        "2. 🏆 View Leaderboard\n"
                        "3. 🔙 Logout",
                        style="blue"
                    ))
                    opt = typer.prompt("Choose option (1-3)").strip()
                    if opt == "1":
                        take_quiz(user)
                    elif opt == "2":
                        view_leaderboard_for_student()
                    elif opt == "3":
                        break
                    else:
                        console.print("[red]Invalid choice[/red]")
        elif choice == "3":
            console.print("[green]👋 Goodbye![/green]")
            break
        else:
            console.print("[red]Invalid choice[/red]")

if __name__ == "__main__":
    app()
