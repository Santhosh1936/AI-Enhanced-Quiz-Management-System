import json
import os
import random
from openai import OpenAI

# =========================
# Data Storage
# =========================
quizzes = {}
results = {}

QUIZZES_FILE = "quizzes.json"
RESULTS_FILE = "results.json"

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
    print("⚠️ Set your OPENAI_API_KEY environment variable first.")
    exit(1)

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
        print(f"⚠️ OpenAI API error: {e}")
        return []

    content = response.choices[0].message.content.strip()

    # Strip ```json or ``` if present
    if content.startswith("```"):
        content = "\n".join(content.split("\n")[1:])  # remove first ```
        if content.endswith("```"):
            content = "\n".join(content.split("\n")[:-1])  # remove last ```
        content = content.strip()

    try:
        questions = json.loads(content)
        assert isinstance(questions, list), "AI did not return a list"
    except Exception as e:
        print(f"⚠️ Could not parse AI response: {e}")
        print("Raw output:", content)
        return []

    return questions


# =========================
# Teacher Functions
# =========================
def create_quiz():
    topic = input("Enter quiz topic: ").strip()
    level = input("Enter difficulty (beginner/intermediate/advanced): ").strip()
    num_questions = int(input("Enter number of questions: ").strip())

    # Use AI to generate questions
    print("\n🎯 Generating questions using AI... Please wait...")
    questions = generate_questions_ai(topic, level, num_questions)

    if not questions:
        print("❌ Failed to generate questions. Try again.")
        return

    quiz_id = generate_quiz_id()
    quizzes[quiz_id] = {"topic": topic, "level": level, "questions": questions}
    save_quizzes()
    print(f"\n✅ Quiz created successfully! Quiz ID: {quiz_id}")


def view_results():
    if not results:
        print("\nNo results available yet.")
        return
    print("\n=== Quiz Results ===")
    for student, data in results.items():
        print(f"{student}: Quiz ID {data['quiz_id']} - Score {data['score']}/{data['total']}")


# =========================
# Student Functions
# =========================
def shuffle_questions_and_options(questions):
    shuffled_questions = []
    for q in questions:
        # Extract only the text part of options
        option_texts = [opt.split(". ", 1)[1] for opt in q["options"]]

        # Shuffle the option texts
        random.shuffle(option_texts)

        # Reassign fixed letters A-D
        letters = ["A", "B", "C", "D"]
        shuffled_options = [f"{letters[i]}. {text}" for i, text in enumerate(option_texts)]

        # Update correct answer
        correct_text = q["answer"].split(". ", 1)[1]  # get text part
        new_answer = None
        for opt in shuffled_options:
            if correct_text == opt.split(". ", 1)[1]:
                new_answer = opt
                break
        if not new_answer:  # fallback
            new_answer = shuffled_options[0]

        shuffled_questions.append({
            "question": q["question"],
            "options": shuffled_options,
            "answer": new_answer
        })

    # Shuffle order of questions
    random.shuffle(shuffled_questions)
    return shuffled_questions


def take_quiz():
    student_name = input("Enter your name: ").strip()
    quiz_id = input("Enter Quiz ID: ").strip()

    if quiz_id not in quizzes:
        print("❌ Quiz ID not found.")
        return

    quiz = quizzes[quiz_id]
    print(f"\nStarting Quiz on '{quiz['topic']}' ({quiz['level']} level)")

    # Shuffle questions and options for this student
    questions = shuffle_questions_and_options(quiz['questions'])

    score = 0
    for i, q in enumerate(questions, start=1):
        print(f"\nQ{i}: {q['question']}")
        for option in q['options']:
            print(option)
        answer = input("Your answer (A/B/C/D): ").strip().upper()
        if answer and q['answer'].startswith(answer):
            score += 1
            print("✅ Correct!")
        else:
            print(f"❌ Wrong! Correct answer: {q['answer']}")

    print(f"\n🏆 {student_name}, your score: {score}/{len(questions)}")

    # Save result
    results[student_name] = {"quiz_id": quiz_id, "score": score, "total": len(questions)}
    save_results()


# =========================
# Main Menu
# =========================
def main_menu():
    while True:
        print("\n=== Online Quiz App ===")
        print("1. Teacher - Create Quiz (AI-generated)")
        print("2. Teacher - View Results")
        print("3. Student - Take Quiz")
        print("4. Exit")
        choice = input("Enter your choice: ").strip()

        if choice == "1":
            create_quiz()
        elif choice == "2":
            view_results()
        elif choice == "3":
            take_quiz()
        elif choice == "4":
            print("Thank you for using the quiz app! 🎉")
            break
        else:
            print("❌ Invalid choice. Try again.")


# =========================
# Run Application
# =========================
if __name__ == "__main__":
    main_menu()
