# StudyPilot AI v2 CLI Database Viewer
from database import get_db_connection

def view_all_data():
    conn = get_db_connection()
    cursor = conn.cursor()

    print("\n" + "="*50)
    print("📋 REGISTERED USERS")
    print("="*50)
    cursor.execute("SELECT id, name, email, role, streak_current, streak_max, last_study_date FROM users")
    users = cursor.fetchall()
    for u in users:
        print(f"ID: {u['id']} | Name: {u['name']} | Email: {u['email']} | Role: {u['role']} | Streak: {u['streak_current']}/{u['streak_max']} (Last: {u['last_study_date']})")
    if not users:
        print("No users found.")

    print("\n" + "="*50)
    print("📚 SUBJECTS")
    print("="*50)
    cursor.execute("SELECT id, user_id, name, priority, difficulty, estimated_hours, status, exam_date FROM subjects")
    subjects = cursor.fetchall()
    for s in subjects:
        print(f"ID: {s['id']} | User ID: {s['user_id']} | Name: {s['name']} | Priority: {s['priority']} | Diff: {s['difficulty']} | Hours: {s['estimated_hours']} | Status: {s['status']} | Exam: {s['exam_date']}")
    if not subjects:
        print("No subjects found.")

    print("\n" + "="*50)
    print("📌 TASKS")
    print("="*50)
    cursor.execute("""
        SELECT t.id, t.subject_id, t.topic, t.title, t.is_completed, t.due_date, s.name as subject_name 
        FROM tasks t JOIN subjects s ON t.subject_id = s.id
    """)
    tasks = cursor.fetchall()
    for t in tasks:
        status = "✓" if t['is_completed'] else "✗"
        print(f"[{status}] ID: {t['id']} | Sub: {t['subject_name']} | Topic: {t['topic']} | Task: {t['title']} | Due: {t['due_date']}")
    if not tasks:
        print("No tasks found.")

    print("\n" + "="*50)
    print("🏆 ACHIEVEMENTS")
    print("="*50)
    cursor.execute("""
        SELECT a.id, a.user_id, a.badge_type, a.earned_at, u.name as user_name 
        FROM achievements a JOIN users u ON a.user_id = u.id
    """)
    achievements = cursor.fetchall()
    for a in achievements:
        print(f"ID: {a['id']} | User: {a['user_name']} | Badge: {a['badge_type']} | Earned At: {a['earned_at']}")
    if not achievements:
        print("No achievements earned yet.")

    print("\n" + "="*50)
    print("📈 DAILY STATISTICS")
    print("="*50)
    cursor.execute("""
        SELECT d.id, d.user_id, d.date, d.study_duration, d.tasks_completed, u.name as user_name 
        FROM daily_stats d JOIN users u ON d.user_id = u.id
    """)
    stats = cursor.fetchall()
    for ds in stats:
        print(f"ID: {ds['id']} | User: {ds['user_name']} | Date: {ds['date']} | Study: {ds['study_duration']} mins | Tasks Done: {ds['tasks_completed']}")
    if not stats:
        print("No daily statistics logged.")

    conn.close()
    print("\n" + "="*50 + "\n")

if __name__ == "__main__":
    view_all_data()