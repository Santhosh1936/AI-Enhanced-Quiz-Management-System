import mysql.connector
import bcrypt

# ===============================
# CONNECT TO DATABASE
# ===============================
conn = mysql.connector.connect(
    host="localhost",
    user="root",            # change if needed
    password="Santhosh@1936",  # replace with your MySQL password
    database="quiz_app"
)
cursor = conn.cursor()

# ===============================
# TEACHER SIGNUP
# ===============================
def signup_teacher(name, email, password):
    hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    query = "INSERT INTO teachers (name, email, password) VALUES (%s, %s, %s)"
    values = (name, email, hashed)
    try:
        cursor.execute(query, values)
        conn.commit()
        print("✅ Teacher signed up successfully!")
    except mysql.connector.Error as err:
        print(f"⚠️ Error: {err}")

# ===============================
# TEACHER LOGIN
# ===============================
def login_teacher(email, password):
    query = "SELECT teacher_id, name, password FROM teachers WHERE email = %s"
    cursor.execute(query, (email,))
    teacher = cursor.fetchone()

    if not teacher:
        print("❌ No teacher found with that email.")
        return None

    teacher_id, name, hashed_pw = teacher

    if bcrypt.checkpw(password.encode('utf-8'), hashed_pw.encode('utf-8')):
        print(f"✅ Welcome, {name} (ID: {teacher_id})!")
        return teacher_id
    else:
        print("❌ Incorrect password.")
        return None

# ===============================
# MAIN TEST
# ===============================
if __name__ == "__main__":
    print("=== Teacher Auth System ===")
    choice = input("1. Signup\n2. Login\nEnter choice: ")

    if choice == "1":
        name = input("Enter name: ")
        email = input("Enter email: ")
        password = input("Enter password: ")
        signup_teacher(name, email, password)

    elif choice == "2":
        email = input("Enter email: ")
        password = input("Enter password: ")
        login_teacher(email, password)

    cursor.close()
    conn.close()
