import json
import os
import random
from openai import OpenAI

# ==============================
# CONFIGURATION
# ==============================
# Replace with your actual API key
API_KEY = os.getenv("openai_api") # or fetch from environment variable

# Initialize OpenAI client
client = OpenAI(api_key=API_KEY)


# ==============================
# FUNCTION: Generate Questions
# ==============================
def generate_questions(topic, level, num_questions=5):
    """
    Generates multiple-choice questions dynamically using OpenAI.
    Returns a list of dictionaries with question, options, and answer.
    """
    prompt = f"""
    Generate {num_questions} {level}-level multiple-choice questions on {topic}.
    Each question should have:
    1. The question text
    2. Four options (A, B, C, D)
    3. The correct answer
    Return the output strictly in valid JSON format.
    Example format:
    [
      {{
        "question": "Sample?",
        "options": ["A. One", "B. Two", "C. Three", "D. Four"],
        "answer": "B. Two"
      }}
    ]
    """

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",  # fast & cost-efficient
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
    except Exception as e:
        print(f"⚠️ Error calling OpenAI API: {e}")
        return []

    # Extract AI content
    content = response.choices[0].message.content.strip()

    # Try parsing JSON
    try:
        questions = json.loads(content)
    except json.JSONDecodeError:
        print("⚠️ Could not parse AI response. Raw output:")
        print(content)
        return []

    return questions


# ==============================
# FUNCTION: Run Quiz
# ==============================
def start_quiz(topic, level):
    print(f"\n🎯 Generating questions on '{topic}' ({level} level)... Please wait...\n")
    questions = generate_questions(topic, level, num_questions=5)

    if not questions:
        print("No questions generated. Please try again.")
        return

    score = 0
    for i, q in enumerate(questions, start=1):
        print(f"\nQ{i}: {q['question']}")
        for option in q['options']:
            print(option)

        answer = input("Your answer (A/B/C/D): ").strip().upper()

        # Check correctness
        if answer and q['answer'].startswith(answer):
            print("✅ Correct!")
            score += 1
        else:
            print(f"❌ Wrong! Correct answer: {q['answer']}")

    print(f"\n🏆 Quiz finished! Your score: {score}/{len(questions)}")


# ==============================
# MAIN EXECUTION
# ==============================
if __name__ == "__main__":
    print("=== Dynamic Quiz App ===")
    topic = input("Enter a topic (e.g., Python, Math, History): ")
    level = input("Enter level (beginner/intermediate/advanced): ")
    start_quiz(topic, level)
