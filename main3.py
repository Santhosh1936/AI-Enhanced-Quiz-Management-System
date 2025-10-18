import mysql.connector
import bcrypt
import json
import random
import openai
import os

# ================== MySQL Connection ==================
db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="Santhosh@1936",
    database="quiz_app"
)
cursor = db.cursor()

# ================== OpenAI Setup ==================
API_KEY = os.getenv("openai_api")  # replace with your actual key or fetch from env
openai.api_key = API_KEY

# ================== AUTH FUNCTIONS ==================
def signup_teacher():
    name = input("Enter name: ")
    email = input("Enter email: ")
    password = input("Enter password: ")

    hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

    try:
        cursor.execute(
            "INSERT INTO teachers (name, email, password) VALUES (%s, %s, %s)",
            (name, email, hashed_pw.decode('utf-8'))
        )
        db.commit()
        print("✅ Signup successful! You can now login.")
    except mysql.connector.Error as err:
        print(f"❌ Error: {err}")

def login_teacher():
    email = input("Enter email: ")
    password = input("Enter password: ")

    cursor.execute("SELECT teacher_id, name, password FROM teachers WHERE email=%s", (email,))
    result = cursor.fetchone()

    if result:
        teacher_id, name, hashed_pw = result
        if bcrypt.checkpw(password.encode('utf-8'), hashed_pw.encode('utf-8')):
            print(f"✅ Welcome, {name}!")
            return teacher_id
    print("❌ Invalid credentials!")
    return None

# ================== AI QUESTION GENERATOR ==================
def generate_questions(topic, level, num_questions=5):
    prompt = f"""
    Generate {num_questions} {level}-level multiple-choice questions on {topic}.
    Each question should have 4 options labeled A-D and the correct answer.
    Return strictly in JSON format like:
    [
      {{"question": "...", "options": ["A. ...","B. ...","C. ...","D. ..."], "answer": "A"}}
    ]
    """
    try:
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        content = response.choices[0].message.content.strip()
        questions = json.loads(content)
        return questions
    except Exception as e:
        print(f"⚠️ Error generating questions: {e}")
        return []

# ================== QUIZ CREATION ==================
def create_quiz(teacher_id):
    topic = input("Enter quiz topic: ")
    level = input("Enter difficulty (beginner/intermediate/advanced): ")
    num_questions = int(input("Enter number of questions: "))

    print("\n🎯 Generating questions using AI...")
    questions = generate_questions(topic, level, num_questions)
    if not questions:
        print("❌ Failed to generate questions.")
        return

    # Insert quiz into DB
    cursor.execute(
        "INSERT INTO quizzes (topic, level, teacher_id) VALUES (%s, %s, %s)",
        (topic, level, teacher_id)
    )
    db.commit()
    quiz_id = cursor.lastrowid
    print(f"✅ Quiz created with ID: {quiz_id}")

    # Insert questions
    for q in questions:
        opts = q['options']
        random.shuffle(opts)  # shuffle options
        # find new index of correct answer
        correct_letter = ['A', 'B', 'C', 'D'][opts.index(next(opt for opt in opts if opt.startswith(q['answer'][0])))]
        cursor.execute(
            "INSERT INTO questions (quiz_id, question, option_a, option_b, option_c, option_d, correct_answer) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (quiz_id, q['question'], opts[0], opts[1], opts[2], opts[3], correct_letter)
        )
    db.commit()
    print(f"✅ {len(questions)} questions saved successfully!")

# ================== TEACHER DASHBOARD ==================
def teacher_dashboard(teacher_id):
    while True:
        print("\n=== Teacher Dashboard ===")
        print("1. Create Quiz")
        print("2. View Results (TODO)")
        print("3. Logout")
        choice = input("Choose an option: ")

        if choice == "1":
            create_quiz(teacher_id)
        elif choice == "2":
            print("📌 View Results function not implemented yet.")
        elif choice == "3":
            print("🔒 Logged out.")
            break
        else:
            print("❌ Invalid choice.")

# ================== MAIN MENU ==================
def main_menu():
    while True:
        print("\n=== Quiz App ===")
        print("1. Teacher Signup")
        print("2. Teacher Login")
        print("3. Exit")
        choice = input("Choose an option: ")

        if choice == "1":
            signup_teacher()
        elif choice == "2":
            teacher_id = login_teacher()
            if teacher_id:
                teacher_dashboard(teacher_id)
        elif choice == "3":
            print("👋 Goodbye!")
            break
        else:
            print("❌ Invalid choice.")

# ================== START APP ==================
if __name__ == "__main__":
    main_menu()
