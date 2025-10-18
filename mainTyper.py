import json
import os
import random
import typer
from rich.console import Console
from rich.table import Table
from openai import OpenAI

# =========================
# App & Console
# =========================
app = typer.Typer()
console = Console()

# =========================
# Data Storage
# =========================
QUIZZES_FILE = "quizzes.json"
RESULTS_FILE = "results.json"

quizzes = {}
results = {}

if os.path.exists(QUIZZES_FILE):
    with open(QUIZZES_FILE, "r") as f:
        quizzes = json.load(f)

if os.path.exists(RESULTS_FILE):
    with open(RESULTS_FILE, "r") as f:
        results = json.load(f)

# =========================
# OpenAI Client
# =========================
API_KEY = os.getenv("openai_api")
if not API_KEY:
    console.print("[red]⚠️ Set your OPENAI_API_KEY environment variable first.[/red]")
    raise typer.Exit()

client = OpenAI(api_key=API_KEY)

# =========================
# Helper Functions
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
# AI Question Generation
# =========================
def generate_questions_ai(topic, level, num_questions):
    prompt = f"""
    Generate {num_questions} {level}-level multiple-choice questions on {topic}.
    Each question should have:
    1. Question text
    2. Four options (A, B, C, D)
    3. Correct answer
    Return the output strictly as valid JSON like this:
    [
      {{
        "question": "Sample question?",
        "options": ["A. Option1", "B. Option2", "C. Option3", "D. Option4"],
        "answer": "B. Option2"
      }}
    ]
    """

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
    except Exception as e:
        console.print(f"[red]⚠️ OpenAI API error: {e}[/red]")
        return []

    content = response.choices[0].message.content.strip()

    if content.startswith("```"):
        content = "\n".join(content.split("\n")[1:])
        if content.endswith("```"):
            content = "\n".join(content.split("\n")[:-1])
        content = content.strip()

    try:
        questions = json.loads(content)
        assert isinstance(questions, list), "AI did not return a list"
    except Exception as e:
        console.print(f"[red]⚠️ Could not parse AI response: {e}[/red]")
        console.print(content)
        return []

    return questions

# =========================
# Student Helpers
# =========================
def shuffle_questions_and_options(questions):
    shuffled_questions = []
    for q in questions:
        option_texts = [opt.split(". ", 1)[1] for opt in q["options"]]
        random.shuffle(option_texts)
        letters = ["A", "B", "C", "D"]
        shuffled_options = [f"{letters[i]}. {text}" for i, text in enumerate(option_texts)]

        correct_text = q["answer"].split(". ", 1)[1]
        new_answer = None
        for opt in shuffled_options:
            if correct_text == opt.split(". ", 1)[1]:
                new_answer = opt
                break
        if not new_answer:
            new_answer = shuffled_options[0]

        shuffled_questions.append({
            "question": q["question"],
            "options": shuffled_options,
            "answer": new_answer
        })

    random.shuffle(shuffled_questions)
    return shuffled_questions

# =========================
# Typer Commands
# =========================
@app.command()
def create_quiz(
    topic: str = typer.Option(..., prompt="Quiz topic"),
    level: str = typer.Option(..., prompt="Difficulty (beginner/intermediate/advanced)"),
    num_questions: int = typer.Option(..., prompt="Number of questions")
):
    """Teacher: Create a new quiz using AI"""
    console.print("\n🎯 Generating questions using AI... Please wait...", style="yellow")
    questions = generate_questions_ai(topic, level, num_questions)

    if not questions:
        console.print("❌ Failed to generate questions. Try again.", style="red")
        raise typer.Exit()

    quiz_id = generate_quiz_id()
    quizzes[quiz_id] = {"topic": topic, "level": level, "questions": questions}
    save_quizzes()
    console.print(f"\n✅ Quiz created successfully! Quiz ID: [bold green]{quiz_id}[/bold green]")

@app.command()
def view_results():
    """Teacher: View quiz results"""
    if not results:
        console.print("\nNo results available yet.", style="yellow")
        return

    table = Table(title="Quiz Results")
    table.add_column("Student", style="cyan")
    table.add_column("Quiz ID", style="magenta")
    table.add_column("Score", style="green")

    for student, data in results.items():
        table.add_row(student, data['quiz_id'], f"{data['score']}/{data['total']}")

    console.print(table)

@app.command()
def take_quiz(
    student_name: str = typer.Option(..., prompt="Enter your name"),
    quiz_id: str = typer.Option(..., prompt="Enter Quiz ID")
):
    """Student: Take a quiz"""
    if quiz_id not in quizzes:
        console.print("❌ Quiz ID not found.", style="red")
        raise typer.Exit()

    quiz = quizzes[quiz_id]
    console.print(f"\nStarting Quiz on '[bold]{quiz['topic']}[/bold]' ({quiz['level']} level)", style="blue")

    questions = shuffle_questions_and_options(quiz['questions'])
    score = 0

    for i, q in enumerate(questions, start=1):
        console.print(f"\n[bold]Q{i}: {q['question']}[/bold]")
        for option in q['options']:
            console.print(option)

        answer = typer.prompt("Your answer (A/B/C/D)").strip().upper()
        if answer and q['answer'].startswith(answer):
            score += 1
            console.print("✅ Correct!", style="green")
        else:
            console.print(f"❌ Wrong! Correct answer: {q['answer']}", style="red")

    console.print(f"\n🏆 {student_name}, your score: [bold]{score}/{len(questions)}[/bold]", style="cyan")
    results[student_name] = {"quiz_id": quiz_id, "score": score, "total": len(questions)}
    save_results()

# =========================
# Run App
# =========================
if __name__ == "__main__":
    app()
