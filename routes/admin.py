from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from database import get_db_connection
from routes.auth import login_required

admin_bp = Blueprint('admin', __name__)

# Helper to verify admin status
def admin_only(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('user_role') != 'admin':
            flash("Access denied. Administrator privileges required.", "danger")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

@admin_bp.route('/admin', methods=['GET'])
@login_required
@admin_only
def panel():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get system statistics
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]

    cursor.execute("SELECT SUM(duration) FROM study_sessions")
    total_duration_sec = cursor.fetchone()[0] or 0
    total_hours = round(total_duration_sec / 3600, 1)

    cursor.execute("SELECT COUNT(*) FROM tasks WHERE is_completed = 1")
    total_tasks_completed = cursor.fetchone()[0]

    # Get list of all users
    cursor.execute("""
        SELECT u.id, u.name, u.email, u.role, u.streak_current, u.streak_max, u.created_at,
               (SELECT COUNT(*) FROM subjects WHERE user_id = u.id) as subject_count,
               (SELECT SUM(duration) FROM study_sessions WHERE user_id = u.id) as user_duration
        FROM users u
        ORDER BY u.created_at DESC
    """)
    users = [dict(row) for row in cursor.fetchall()]
    conn.close()

    # Process duration for user display
    for u in users:
        u['hours_logged'] = round((u['user_duration'] or 0) / 3600, 1)

    return render_template('admin.html', 
                           total_users=total_users, 
                           total_hours=total_hours, 
                           total_tasks_completed=total_tasks_completed, 
                           users=users)

@admin_bp.route('/admin/delete_user/<int:id>', methods=['POST'])
@login_required
@admin_only
def delete_user(id):
    if id == session['user_id']:
        flash("You cannot delete your own admin account!", "warning")
        return redirect(url_for('admin.panel'))

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Cascade deletes will clean up due to foreign keys, but we double-check or just execute
        cursor.execute("DELETE FROM users WHERE id = ?", (id,))
        conn.commit()
        flash("User and all associated data deleted successfully.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error deleting user: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('admin.panel'))

@admin_bp.route('/admin/make_admin/<int:id>', methods=['POST'])
@login_required
@admin_only
def make_admin(id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE users SET role = 'admin' WHERE id = ?", (id,))
        conn.commit()
        flash("User promoted to Administrator.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error updating user: {str(e)}", "danger")
    finally:
        conn.close()

    return redirect(url_for('admin.panel'))
