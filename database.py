import sqlite3

conn = sqlite3.connect("database.db")

cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS students(

    id INTEGER PRIMARY KEY AUTOINCREMENT,

    name TEXT,

    semester INTEGER,

    exam_date TEXT,

    days_remaining INTEGER
)
""")

conn.commit()
conn.close()

print("Database Created Successfully!")