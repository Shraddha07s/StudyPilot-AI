import werkzeug
werkzeug.__version__ = "3.1.3"
from flask import Flask, render_template, redirect, url_for, session, flash, request
from database import init_db, get_db_connection
from routes.auth import auth_bp, login_required
from routes.subjects import subjects_bp
from routes.tracker import tracker_bp
from routes.ai import ai_bp
from routes.admin import admin_bp
from datetime import datetime
import os

app = Flask(__name__)
app.secret_key = os.urandom(24) if not os.environ.get('FLASK_DEBUG') else 'studypilot_v2_secret_key_98765'

# Auto-initialize database on startup
init_db()

# Register Blueprints
app.register_blueprint(auth_bp)
app.register_blueprint(subjects_bp)
app.register_blueprint(tracker_bp)
app.register_blueprint(ai_bp)
app.register_blueprint(admin_bp)

@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/dashboard')
@login_required
def dashboard():
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Fetch user data (streak)
    cursor.execute("SELECT streak_current, streak_max, last_study_date FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    current_streak = user['streak_current'] or 0
    max_streak = user['streak_max'] or 0

    # Determine reward level
    reward_level = "Bronze Learner"
    if current_streak >= 30:
        reward_level = "Study Warrior"
    elif current_streak >= 15:
        reward_level = "Gold Learner"
    elif current_streak >= 7:
        reward_level = "Silver Learner"

    # 2. Fetch subject counts and priority breakdowns
    cursor.execute("SELECT * FROM subjects WHERE user_id = ?", (user_id,))
    subjects = [dict(row) for row in cursor.fetchall()]

    total_subjects = len(subjects)
    high_count = sum(1 for s in subjects if s['priority'] == 'H')
    medium_count = sum(1 for s in subjects if s['priority'] == 'M')
    low_count = sum(1 for s in subjects if s['priority'] == 'L')

    # 3. Calculate Completion Percentage (Completed Tasks / Total Tasks * 100)
    cursor.execute("""
        SELECT COUNT(*) FROM tasks t
        JOIN subjects s ON t.subject_id = s.id
        WHERE s.user_id = ?
    """, (user_id,))
    total_tasks = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM tasks t
        JOIN subjects s ON t.subject_id = s.id
        WHERE s.user_id = ? AND t.is_completed = 1
    """, (user_id,))
    completed_tasks = cursor.fetchone()[0]

    if total_tasks > 0:
        completion_percentage = round((completed_tasks / total_tasks) * 100)
    else:
        # If no tasks exist, base it on completed subjects
        completed_subjects = sum(1 for s in subjects if s['status'] == 'Completed')
        completion_percentage = round((completed_subjects / total_subjects) * 100) if total_subjects > 0 else 0

    # 4. Exam Countdown Center
    # Find closest upcoming exam
    upcoming_exams = []
    days_remaining = None
    urgent_subjects = []

    today = datetime.today()
    for s in subjects:
        if s['exam_date']:
            try:
                exam_dt = datetime.strptime(s['exam_date'], '%Y-%m-%d')
                diff = (exam_dt - today).days
                s['days_left'] = diff
                if diff >= 0:
                    upcoming_exams.append(s)
                    if diff <= 7 and s['status'] != 'Completed':
                        urgent_subjects.append(s)
            except ValueError:
                pass

    upcoming_exams = sorted(upcoming_exams, key=lambda x: x['days_left'])
    if upcoming_exams:
        days_remaining = upcoming_exams[0]['days_left']

    # 5. Smart Recommendation Engine
    recommendations = []
    # Identify active (incomplete) subjects
    active_subjects = []
    for s in subjects:
        if s['status'] != 'Completed':
            # get task numbers
            cursor.execute("SELECT COUNT(*) FROM tasks WHERE subject_id = ?", (s['id'],))
            s_total = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM tasks WHERE subject_id = ? AND is_completed = 1", (s['id'],))
            s_completed = cursor.fetchone()[0]
            s['total_tasks'] = s_total
            s['completed_tasks'] = s_completed
            s['pct'] = round((s_completed / s_total * 100) if s_total > 0 else 0)
            active_subjects.append(s)

    # recommendation rule 1: High priority subjects lagging behind
    for s in active_subjects:
        if s['priority'] == 'H' and s['pct'] < 50:
            recommendations.append({
                "type": "warning",
                "message": f"Focus on <b>{s['name']}</b> today. It has High Priority and is only {s['pct']}% completed."
            })

    # recommendation rule 2: Near exam deadline
    for s in active_subjects:
        if s['exam_date']:
            try:
                ed = datetime.strptime(s['exam_date'], '%Y-%m-%d')
                diff = (ed - today).days
                if 0 <= diff <= 7 and s['pct'] < 80:
                    recommendations.append({
                        "type": "danger",
                        "message": f"<b>{s['name']}</b> exam is in {diff} days! You are only {s['pct']}% complete."
                    })
            except ValueError:
                pass

    # recommendation rule 3: Less study hours
    cursor.execute("""
        SELECT s.name, SUM(ss.duration) as dur 
        FROM study_sessions ss
        JOIN subjects s ON ss.subject_id = s.id
        WHERE ss.user_id = ?
        GROUP BY ss.subject_id
    """, (user_id,))
    logged_durations = {row['name']: row['dur'] for row in cursor.fetchall()}
    for s in active_subjects:
        dur_sec = logged_durations.get(s['name'], 0)
        dur_hours = round(dur_sec / 3600, 1)
        if dur_hours < 2.0 and s['priority'] in ('H', 'M'):
            recommendations.append({
                "type": "info",
                "message": f"<b>{s['name']}</b> has only {dur_hours} hours logged. Try scheduling a study session."
            })

    # Default recommendation
    if not recommendations:
        if active_subjects:
            recommendations.append({
                "type": "success",
                "message": "Keep it up! Your subjects are on track. Continue with your scheduled tasks."
            })
        else:
            recommendations.append({
                "type": "primary",
                "message": "No active subjects! Add your subjects and tasks to start planning your studies."
            })

    # 6. Automatic Daily Study Plan (Today & Tomorrow allocation)
    today_plan = []
    tomorrow_plan = []
    
    weights = {'H': 3, 'M': 2, 'L': 1}
    total_score = 0
    scored_subjects = []

    for s in active_subjects:
        p_weight = weights.get(s['priority'], 1)
        # diff weight: Hard=3, Medium=2, Easy=1
        d_weight = 3 if s['difficulty'] == 'Hard' else (2 if s['difficulty'] == 'Medium' else 1)
        
        # Calculate countdown factor: high factor if exam is close
        countdown_factor = 1.0
        if s['exam_date']:
            try:
                ed = datetime.strptime(s['exam_date'], '%Y-%m-%d')
                diff = (ed - today).days
                if diff > 0:
                    countdown_factor = 1.0 + (10.0 / diff)
                elif diff == 0:
                    countdown_factor = 11.0
            except ValueError:
                pass
                
        score = (p_weight * 1.5 + d_weight * 1.0) * countdown_factor
        scored_subjects.append((s, score))
        total_score += score

    # Allocate a total of 4 study hours today and tomorrow
    if scored_subjects:
        # Sort subjects by planning score descending
        scored_subjects = sorted(scored_subjects, key=lambda x: x[1], reverse=True)
        
        # Allocate Today
        for s, score in scored_subjects:
            share = score / total_score
            hours = round(share * 4.0, 1)
            if hours > 0.4:  # Only schedule if at least 25-30 mins
                today_plan.append({"name": s['name'], "hours": hours})
                
        # Allocate Tomorrow (alternate order/shares slightly for variety)
        for s, score in reversed(scored_subjects):
            share = score / total_score
            hours = round(share * 4.0, 1)
            if hours > 0.4:
                tomorrow_plan.append({"name": s['name'], "hours": hours})
    
    conn.close()

    return render_template(
        'dashboard.html',
        total_subjects=total_subjects,
        high_count=high_count,
        medium_count=medium_count,
        low_count=low_count,
        completion_percentage=completion_percentage,
        current_streak=current_streak,
        max_streak=max_streak,
        reward_level=reward_level,
        days_remaining=days_remaining,
        upcoming_exams=upcoming_exams,
        urgent_subjects=urgent_subjects,
        recommendations=recommendations[:3], # Show top 3 suggestions
        today_plan=today_plan,
        tomorrow_plan=tomorrow_plan
    )

@app.errorhandler(404)
def page_not_found(e):
    return render_template('base.html', error_code=404, error_message="Page Not Found"), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('base.html', error_code=500, error_message="Internal Server Error"), 500

if __name__ == "__main__":
    app.run(debug=True)