import mysql.connector

# ===============================
# CONNECT TO DATABASE
# ===============================
conn = mysql.connector.connect(
    host="localhost",      # change if not local
    user="root",           # your MySQL username
    password="Santhosh@1936",  # your MySQL password
    database="quiz_app"
)
cursor = conn.cursor()

# ===============================
# INSERT TEACHER (SIGNUP)
# ===============================
def insert_teacher(name, email, password):
    query = "INSERT INTO teachers (name, email, password) VALUES (%s, %s, %s)"
    values = (name, email, password)
    try:
        cursor.execute(query, values)
        conn.commit()
        print("✅ Teacher inserted successfully!")
    except mysql.connector.Error as err:
        print(f"⚠️ Error: {err}")

# ===============================
# FETCH TEACHERS
# ===============================
def fetch_teachers():
    cursor.execute("SELECT teacher_id, name, email FROM teachers")
    teachers = cursor.fetchall()
    print("\n=== Teachers in Database ===")
    for t in teachers:
        print(f"ID: {t[0]} | Name: {t[1]} | Email: {t[2]}")

# ===============================
# MAIN TEST
# ===============================
if __name__ == "__main__":
    insert_teacher("John Doe", "john@example.com", "password123")
    fetch_teachers()

    cursor.close()
    conn.close()
