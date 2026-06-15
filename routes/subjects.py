from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from database import get_db_connection
from routes.auth import login_required
from datetime import datetime

subjects_bp = Blueprint('subjects', __name__)

# Helper to check subject ownership
def check_subject_ownership(subject_id, user_id, cursor=None):
    if cursor:
        cursor.execute("SELECT user_id FROM subjects WHERE id = ?", (subject_id,))
        row = cursor.fetchone()
        return row and row['user_id'] == user_id
    else:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT user_id FROM subjects WHERE id = ?", (subject_id,))
        row = cur.fetchone()
        conn.close()
        return row and row['user_id'] == user_id

# Helper to award "First Study Plan" achievement
def award_first_plan_badge(user_id, cursor=None):
    conn_provided = cursor is not None
    if not conn_provided:
        conn = get_db_connection()
        cur = conn.cursor()
    else:
        cur = cursor
    try:
        cur.execute("INSERT OR IGNORE INTO achievements (user_id, badge_type) VALUES (?, ?)", (user_id, 'first_plan'))
        if not conn_provided:
            conn.commit()
    except Exception as e:
        print(f"Error awarding first plan badge: {e}")
    finally:
        if not conn_provided:
            conn.close()

# Helper to award "Exam Crusher" achievement
def check_and_award_exam_crusher(user_id, subject_id, cursor=None):
    conn_provided = cursor is not None
    if not conn_provided:
        conn = get_db_connection()
        cur = conn.cursor()
    else:
        cur = cursor
    try:
        cur.execute("SELECT status FROM subjects WHERE id = ?", (subject_id,))
        subject = cur.fetchone()
        if subject and subject['status'] == 'Completed':
            cur.execute("INSERT OR IGNORE INTO achievements (user_id, badge_type) VALUES (?, ?)", (user_id, 'exam_crusher'))
            if not conn_provided:
                conn.commit()
    except Exception as e:
        print(f"Error awarding exam crusher badge: {e}")
    finally:
        if not conn_provided:
            conn.close()

# Helper to check and award "Productivity Master" badge (completed tasks >= 30)
def check_tasks_badges(user_id, cursor=None):
    conn_provided = cursor is not None
    if not conn_provided:
        conn = get_db_connection()
        cur = conn.cursor()
    else:
        cur = cursor
    try:
        # Count completed tasks for user
        cur.execute("""
            SELECT COUNT(*) FROM tasks t
            JOIN subjects s ON t.subject_id = s.id
            WHERE s.user_id = ? AND t.is_completed = 1
        """, (user_id,))
        completed_count = cur.fetchone()[0]

        if completed_count >= 30:
            cur.execute("INSERT OR IGNORE INTO achievements (user_id, badge_type) VALUES (?, ?)", (user_id, 'tasks_30'))
            if not conn_provided:
                conn.commit()
    except Exception as e:
        print(f"Error awarding tasks badges: {e}")
    finally:
        if not conn_provided:
            conn.close()

@subjects_bp.route('/subjects', methods=['GET'])
@login_required
def list_subjects():
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get subjects with completed/total tasks count
    cursor.execute("""
        SELECT s.*, 
               (SELECT COUNT(*) FROM tasks WHERE subject_id = s.id) as total_tasks,
               (SELECT COUNT(*) FROM tasks WHERE subject_id = s.id AND is_completed = 1) as completed_tasks
        FROM subjects s
        WHERE s.user_id = ?
        ORDER BY s.name ASC
    """, (user_id,))
    subjects = [dict(row) for row in cursor.fetchall()]
    conn.close()

    # Calculate completion percentage for each subject
    for s in subjects:
        if s['total_tasks'] > 0:
            s['completion_rate'] = round((s['completed_tasks'] / s['total_tasks']) * 100)
        else:
            s['completion_rate'] = 100 if s['status'] == 'Completed' else 0

    return render_template('subjects.html', subjects=subjects)

@subjects_bp.route('/subjects/add', methods=['POST'])
@login_required
def add_subject():
    user_id = session['user_id']
    name = request.form.get('name', '').strip()
    priority = request.form.get('priority', 'L')
    difficulty = request.form.get('difficulty', 'Medium')
    estimated_hours = float(request.form.get('estimated_hours', 0.0) or 0.0)
    exam_date = request.form.get('exam_date', '')

    if not name:
        flash("Subject name is required.", "danger")
        return redirect(url_for('subjects.list_subjects'))

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO subjects (user_id, name, priority, difficulty, estimated_hours, status, exam_date)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (user_id, name, priority, difficulty, estimated_hours, 'Not Started', exam_date))
        # Award First Study Plan badge
        award_first_plan_badge(user_id, cursor=cursor)
        
        conn.commit()
        
        flash("Subject added successfully!", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error adding subject: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.list_subjects'))

@subjects_bp.route('/subjects/edit/<int:id>', methods=['POST'])
@login_required
def edit_subject(id):
    user_id = session['user_id']
    if not check_subject_ownership(id, user_id):
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.list_subjects'))

    name = request.form.get('name', '').strip()
    priority = request.form.get('priority', 'L')
    difficulty = request.form.get('difficulty', 'Medium')
    estimated_hours = float(request.form.get('estimated_hours', 0.0) or 0.0)
    status = request.form.get('status', 'Not Started')
    exam_date = request.form.get('exam_date', '')

    if not name:
        flash("Subject name is required.", "danger")
        return redirect(url_for('subjects.list_subjects'))

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE subjects 
            SET name = ?, priority = ?, difficulty = ?, estimated_hours = ?, status = ?, exam_date = ?
            WHERE id = ?
        """, (name, priority, difficulty, estimated_hours, status, exam_date, id))
        # Check if completed badge should be awarded
        check_and_award_exam_crusher(user_id, id, cursor=cursor)
        
        conn.commit()
        
        flash("Subject updated successfully!", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error updating subject: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.list_subjects'))

@subjects_bp.route('/subjects/delete/<int:id>', methods=['POST'])
@login_required
def delete_subject(id):
    user_id = session['user_id']
    if not check_subject_ownership(id, user_id):
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.list_subjects'))

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM subjects WHERE id = ?", (id,))
        conn.commit()
        flash("Subject deleted successfully.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error deleting subject: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.list_subjects'))

# --- Tasks Routes ---

@subjects_bp.route('/subjects/<int:subject_id>/tasks', methods=['GET'])
@login_required
def list_tasks(subject_id):
    user_id = session['user_id']
    if not check_subject_ownership(subject_id, user_id):
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.list_subjects'))

    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get subject info
    cursor.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,))
    subject = dict(cursor.fetchone())

    # Get tasks for this subject
    cursor.execute("SELECT * FROM tasks WHERE subject_id = ? ORDER BY topic ASC, created_at ASC", (subject_id,))
    tasks = [dict(row) for row in cursor.fetchall()]
    conn.close()

    # Group tasks by topic for hierarchy presentation
    grouped_tasks = {}
    for task in tasks:
        topic = task['topic']
        if topic not in grouped_tasks:
            grouped_tasks[topic] = []
        grouped_tasks[topic].append(task)

    return render_template('tasks.html', subject=subject, grouped_tasks=grouped_tasks)

@subjects_bp.route('/tasks/add', methods=['POST'])
@login_required
def add_task():
    user_id = session['user_id']
    subject_id = int(request.form.get('subject_id'))
    topic = request.form.get('topic', '').strip() or 'General'
    title = request.form.get('title', '').strip()
    due_date = request.form.get('due_date', '')

    if not check_subject_ownership(subject_id, user_id):
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.list_subjects'))

    if not title:
        flash("Task title is required.", "danger")
        return redirect(url_for('subjects.list_tasks', subject_id=subject_id))

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO tasks (subject_id, topic, title, is_completed, due_date)
            VALUES (?, ?, ?, 0, ?)
        """, (subject_id, topic, title, due_date))
        conn.commit()
        
        # If subject was Completed, change it back to In Progress because a new task has been added
        cursor.execute("SELECT status FROM subjects WHERE id = ?", (subject_id,))
        sub_status = cursor.fetchone()['status']
        if sub_status == 'Completed':
            cursor.execute("UPDATE subjects SET status = 'In Progress' WHERE id = ?", (subject_id,))
            conn.commit()

        flash("Task added successfully!", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error adding task: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.list_tasks', subject_id=subject_id))

@subjects_bp.route('/tasks/edit/<int:id>', methods=['POST'])
@login_required
def edit_task(id):
    user_id = session['user_id']
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT subject_id FROM tasks WHERE id = ?", (id,))
    task_row = cursor.fetchone()
    
    if not task_row or not check_subject_ownership(task_row['subject_id'], user_id):
        conn.close()
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.list_subjects'))

    subject_id = task_row['subject_id']
    topic = request.form.get('topic', '').strip() or 'General'
    title = request.form.get('title', '').strip()
    due_date = request.form.get('due_date', '')

    if not title:
        flash("Task title is required.", "danger")
        conn.close()
        return redirect(url_for('subjects.list_tasks', subject_id=subject_id))

    try:
        cursor.execute("""
            UPDATE tasks 
            SET topic = ?, title = ?, due_date = ?
            WHERE id = ?
        """, (topic, title, due_date, id))
        conn.commit()
        flash("Task updated successfully!", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error updating task: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.list_tasks', subject_id=subject_id))

@subjects_bp.route('/tasks/toggle/<int:id>', methods=['POST'])
@login_required
def toggle_task(id):
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT subject_id, is_completed FROM tasks WHERE id = ?", (id,))
    task_row = cursor.fetchone()
    
    if not task_row or not check_subject_ownership(task_row['subject_id'], user_id, cursor=cursor):
        conn.close()
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    subject_id = task_row['subject_id']
    new_state = 1 if task_row['is_completed'] == 0 else 0
    today_str = datetime.today().strftime('%Y-%m-%d')

    try:
        # Toggle task status
        cursor.execute("UPDATE tasks SET is_completed = ? WHERE id = ?", (new_state, id))
        
        # Update daily activity log for tasks completed
        if new_state == 1:
            cursor.execute("""
                INSERT INTO daily_stats (user_id, date, tasks_completed)
                VALUES (?, ?, 1)
                ON CONFLICT(user_id, date) 
                DO UPDATE SET tasks_completed = tasks_completed + 1
            """, (user_id, today_str))
        else:
            cursor.execute("""
                INSERT INTO daily_stats (user_id, date, tasks_completed)
                VALUES (?, ?, 0)
                ON CONFLICT(user_id, date) 
                DO UPDATE SET tasks_completed = max(0, tasks_completed - 1)
            """, (user_id, today_str))

        # Re-evaluate subject status: if all tasks completed, set subject to Completed, else In Progress
        cursor.execute("SELECT COUNT(*) FROM tasks WHERE subject_id = ?", (subject_id,))
        total_tasks = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM tasks WHERE subject_id = ? AND is_completed = 1", (subject_id,))
        completed_tasks = cursor.fetchone()[0]

        if total_tasks > 0 and total_tasks == completed_tasks:
            cursor.execute("UPDATE subjects SET status = 'Completed' WHERE id = ?", (subject_id,))
            # Try to award exam crusher badge
            check_and_award_exam_crusher(user_id, subject_id, cursor=cursor)
        else:
            cursor.execute("UPDATE subjects SET status = 'In Progress' WHERE id = ?", (subject_id,))

        # Check for 30 completed tasks achievement
        check_tasks_badges(user_id, cursor=cursor)

        conn.commit()

        # Calculate new subject metrics
        cursor.execute("SELECT COUNT(*) FROM tasks WHERE subject_id = ?", (subject_id,))
        updated_total = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM tasks WHERE subject_id = ? AND is_completed = 1", (subject_id,))
        updated_completed = cursor.fetchone()[0]
        completion_rate = round((updated_completed / updated_total) * 100) if updated_total > 0 else 0

        # Calculate total dashboard progress
        cursor.execute("""
            SELECT COUNT(*) FROM tasks t JOIN subjects s ON t.subject_id = s.id WHERE s.user_id = ?
        """, (user_id,))
        all_tasks = cursor.fetchone()[0]
        cursor.execute("""
            SELECT COUNT(*) FROM tasks t JOIN subjects s ON t.subject_id = s.id WHERE s.user_id = ? AND t.is_completed = 1
        """, (user_id,))
        all_completed = cursor.fetchone()[0]
        total_completion_rate = round((all_completed / all_tasks) * 100) if all_tasks > 0 else 0

        return jsonify({
            "success": True, 
            "is_completed": new_state == 1,
            "completion_rate": completion_rate,
            "total_completion_rate": total_completion_rate
        })
    except Exception as e:
        conn.rollback()
        return jsonify({"success": False, "message": str(e)}), 500
    finally:
        conn.close()

@subjects_bp.route('/tasks/delete/<int:id>', methods=['POST'])
@login_required
def delete_task(id):
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT subject_id, is_completed FROM tasks WHERE id = ?", (id,))
    task_row = cursor.fetchone()
    
    if not task_row or not check_subject_ownership(task_row['subject_id'], user_id):
        conn.close()
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.list_subjects'))

    subject_id = task_row['subject_id']
    was_completed = task_row['is_completed']

    try:
        cursor.execute("DELETE FROM tasks WHERE id = ?", (id,))
        
        # If task was completed, we might need to decrement tasks_completed in daily stats if it was done today
        today_str = datetime.today().strftime('%Y-%m-%d')
        if was_completed:
            cursor.execute("""
                UPDATE daily_stats 
                SET tasks_completed = max(0, tasks_completed - 1)
                WHERE user_id = ? AND date = ?
            """, (user_id, today_str))

        # Re-evaluate subject status
        cursor.execute("SELECT COUNT(*) FROM tasks WHERE subject_id = ?", (subject_id,))
        total_tasks = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM tasks WHERE subject_id = ? AND is_completed = 1", (subject_id,))
        completed_tasks = cursor.fetchone()[0]

        if total_tasks > 0 and total_tasks == completed_tasks:
            cursor.execute("UPDATE subjects SET status = 'Completed' WHERE id = ?", (subject_id,))
        elif total_tasks > 0:
            cursor.execute("UPDATE subjects SET status = 'In Progress' WHERE id = ?", (subject_id,))
        else:
            cursor.execute("UPDATE subjects SET status = 'Not Started' WHERE id = ?", (subject_id,))
            
        conn.commit()
        flash("Task deleted successfully.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error deleting task: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.list_tasks', subject_id=subject_id))

# --- Notes and Resource Library Routes ---

@subjects_bp.route('/notes', methods=['GET'])
@login_required
def workspace():
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get user's subjects
    cursor.execute("SELECT id, name FROM subjects WHERE user_id = ? ORDER BY name ASC", (user_id,))
    subjects = [dict(row) for row in cursor.fetchall()]

    # Get all notes
    cursor.execute("""
        SELECT n.*, s.name as subject_name 
        FROM notes n
        JOIN subjects s ON n.subject_id = s.id
        WHERE n.user_id = ?
        ORDER BY n.updated_at DESC
    """, (user_id,))
    notes = [dict(row) for row in cursor.fetchall()]

    # Get all resources
    cursor.execute("""
        SELECT r.*, s.name as subject_name 
        FROM resources r
        JOIN subjects s ON r.subject_id = s.id
        WHERE r.user_id = ?
        ORDER BY r.created_at DESC
    """, (user_id,))
    resources = [dict(row) for row in cursor.fetchall()]

    conn.close()

    # Group notes by subject for UI convenience
    grouped_notes = {}
    grouped_resources = {}
    for sub in subjects:
        grouped_notes[sub['id']] = []
        grouped_resources[sub['id']] = []

    for n in notes:
        sub_id = n['subject_id']
        if sub_id not in grouped_notes:
            grouped_notes[sub_id] = []
        grouped_notes[sub_id].append(n)

    for r in resources:
        sub_id = r['subject_id']
        if sub_id not in grouped_resources:
            grouped_resources[sub_id] = []
        grouped_resources[sub_id].append(r)

    return render_template('notes.html', 
                           subjects=subjects, 
                           notes=notes, 
                           resources=resources,
                           grouped_notes=grouped_notes, 
                           grouped_resources=grouped_resources)

@subjects_bp.route('/notes/add', methods=['POST'])
@login_required
def add_note():
    user_id = session['user_id']
    subject_id = int(request.form.get('subject_id'))
    title = request.form.get('title', '').strip()
    content = request.form.get('content', '').strip()

    if not check_subject_ownership(subject_id, user_id):
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.workspace'))

    if not title or not content:
        flash("Title and Content are required.", "danger")
        return redirect(url_for('subjects.workspace'))

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO notes (user_id, subject_id, title, content)
            VALUES (?, ?, ?, ?)
        """, (user_id, subject_id, title, content))
        conn.commit()
        flash("Note saved successfully!", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error saving note: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.workspace'))

@subjects_bp.route('/notes/edit/<int:id>', methods=['POST'])
@login_required
def edit_note(id):
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT subject_id FROM notes WHERE id = ?", (id,))
    note_row = cursor.fetchone()
    
    if not note_row or not check_subject_ownership(note_row['subject_id'], user_id):
        conn.close()
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.workspace'))

    title = request.form.get('title', '').strip()
    content = request.form.get('content', '').strip()
    today_now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    if not title or not content:
        flash("Title and Content are required.", "danger")
        conn.close()
        return redirect(url_for('subjects.workspace'))

    try:
        cursor.execute("""
            UPDATE notes 
            SET title = ?, content = ?, updated_at = ?
            WHERE id = ?
        """, (title, content, today_now, id))
        conn.commit()
        flash("Note updated successfully!", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error updating note: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.workspace'))

@subjects_bp.route('/notes/delete/<int:id>', methods=['POST'])
@login_required
def delete_note(id):
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT subject_id FROM notes WHERE id = ?", (id,))
    note_row = cursor.fetchone()
    
    if not note_row or not check_subject_ownership(note_row['subject_id'], user_id):
        conn.close()
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.workspace'))

    try:
        cursor.execute("DELETE FROM notes WHERE id = ?", (id,))
        conn.commit()
        flash("Note deleted successfully.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error deleting note: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.workspace'))

@subjects_bp.route('/resources/add', methods=['POST'])
@login_required
def add_resource():
    user_id = session['user_id']
    subject_id = int(request.form.get('subject_id'))
    title = request.form.get('title', '').strip()
    res_type = request.form.get('type', 'Link')
    url = request.form.get('url', '').strip()

    if not check_subject_ownership(subject_id, user_id):
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.workspace'))

    if not title or not url:
        flash("Resource title and URL are required.", "danger")
        return redirect(url_for('subjects.workspace'))

    # Quick url clean
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO resources (user_id, subject_id, title, type, url)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, subject_id, title, res_type, url))
        conn.commit()
        flash("Resource added to library!", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error adding resource: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.workspace'))

@subjects_bp.route('/resources/delete/<int:id>', methods=['POST'])
@login_required
def delete_resource(id):
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT subject_id FROM resources WHERE id = ?", (id,))
    res_row = cursor.fetchone()
    
    if not res_row or not check_subject_ownership(res_row['subject_id'], user_id):
        conn.close()
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects.workspace'))

    try:
        cursor.execute("DELETE FROM resources WHERE id = ?", (id,))
        conn.commit()
        flash("Resource removed from library.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error removing resource: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('subjects.workspace'))
