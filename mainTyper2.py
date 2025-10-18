import json
import os
import random
import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from openai import OpenAI

app = typer.Typer()
console = Console()

# =========================
# Data Files
# =========================
QUIZZES_FILE = "quizzes.json"
RESULTS_FILE = "results.json"

quizzes, results = {}, {}
if os.path.exists(QUIZZES_FILE):
    with open(QUIZZES_FILE, "r") as f:
        quizzes = json.load(f)
if os.path.exists(RESULTS_FILE):
    with open(RESULTS_FILE, "r") as f:
        results = json.load(f)

# =========================
# OpenAI Setup
# =========================
API_KEY = os.getenv("openai_api")
if not API_KEY:
    console.print("[red]⚠️ Please set OPENAI_API_KEY environment variable.[/red]")
    raise typer.Exit()
client = OpenAI(api_key=API_KEY)

# =========================
# Helpers
# =========================
def save_quizzes():
    with open(QUIZZES_FILE, "w") as f:
        json.dump(quizzes, f, indent=4)

def save_results():
    with open(RESULTS_FILE, "w") as f:
        json.dump(results, f, indent=4)

def generate_quiz_id():
    return "quiz" + str(random.randint(1000, 9999))

# =========================
# AI Quiz Generation (Fixed)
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

        # Remove ```json fences if present
        if content.startswith("```"):
            content = "\n".join(content.split("\n")[1:])
            if content.endswith("```"):
                content = "\n".join(content.split("\n")[:-1])
            content = content.strip()

        # Try parsing JSON
        questions = json.loads(content)
        if not isinstance(questions, list):
            raise ValueError("AI returned non-list JSON")
        return questions

    except Exception as e:
        console.print(f"[red]❌ AI generation failed: {e}[/red]")
        console.print("[yellow]Raw AI response for debugging:[/yellow]")
        console.print(content if 'content' in locals() else "No response received")
        return []

# =========================
# Shuffle Helper
# =========================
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
# Core Functions
# =========================
def create_quiz():
    topic = typer.prompt("Enter topic")
    level = typer.prompt("Enter difficulty (beginner/intermediate/advanced)")
    num_questions = typer.prompt("Number of questions", type=int)

    console.print("[yellow]⏳ Generating quiz...[/yellow]")
    qs = generate_questions_ai(topic, level, num_questions)
    if not qs:
        console.print("[red]❌ Could not create quiz.[/red]")
        return

    quiz_id = generate_quiz_id()
    quizzes[quiz_id] = {"topic": topic, "level": level, "questions": qs}
    save_quizzes()
    console.print(f"[green]✅ Quiz created! ID: {quiz_id}[/green]")

def view_results():
    if not results:
        console.print("[yellow]No results yet.[/yellow]")
        return
    table = Table(title="Quiz Results")
    table.add_column("Student", style="cyan")
    table.add_column("Quiz ID", style="magenta")
    table.add_column("Score", style="green")
    for student, data in results.items():
        table.add_row(student, data["quiz_id"], f"{data['score']}/{data['total']}")
    console.print(table)

def take_quiz():
    student = typer.prompt("Enter your name")
    quiz_id = typer.prompt("Enter Quiz ID")
    if quiz_id not in quizzes:
        console.print("[red]❌ Quiz not found.[/red]")
        return

    quiz = quizzes[quiz_id]
    console.print(Panel.fit(f"📘 {quiz['topic']} ({quiz['level']}) Quiz", style="blue"))

    questions = shuffle_questions(quiz["questions"])
    score = 0
    for i, q in enumerate(questions, 1):
        console.print(f"\n[bold]Q{i}: {q['question']}[/bold]")
        for o in q["options"]:
            console.print(o)
        ans = typer.prompt("Your answer (A/B/C/D)").strip().upper()
        if ans and q["answer"].startswith(ans):
            score += 1
            console.print("[green]✅ Correct![/green]")
        else:
            console.print(f"[red]❌ Wrong. Correct: {q['answer']}[/red]")

    console.print(f"\n🏆 {student} scored {score}/{len(questions)}")
    results[student] = {"quiz_id": quiz_id, "score": score, "total": len(questions)}
    save_results()

# =========================
# Rich Dashboard Menu
# =========================
@app.command()
def dashboard():
    while True:
        console.print(Panel.fit(
            "[bold cyan]Quiz App Dashboard[/bold cyan]\n\n"
            "1. 📝 Create Quiz (Teacher)\n"
            "2. 🎯 Take Quiz (Student)\n"
            "3. 📊 View Results\n"
            "4. ❌ Exit",
            style="purple"
        ))
        choice = typer.prompt("Choose option (1-4)")
        if choice == "1":
            create_quiz()
        elif choice == "2":
            take_quiz()
        elif choice == "3":
            view_results()
        elif choice == "4":
            console.print("[bold green]👋 Goodbye![/bold green]")
            break
        else:
            console.print("[red]Invalid choice, try again.[/red]")

if __name__ == "__main__":
    app()
