from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify, make_response
from database import get_db_connection
from routes.auth import login_required
from datetime import datetime, timedelta
import csv
from io import StringIO, BytesIO

# Import reportlab parts
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

tracker_bp = Blueprint('tracker', __name__)

def update_streak_and_check_badges(user_id, cursor=None):
    conn_provided = cursor is not None
    if not conn_provided:
        conn = get_db_connection()
        cur = conn.cursor()
    else:
        cur = cursor
        
    today_str = datetime.today().strftime('%Y-%m-%d')
    yesterday_str = (datetime.today() - timedelta(days=1)).strftime('%Y-%m-%d')
    
    # Get user streak details
    cur.execute("SELECT streak_current, streak_max, last_study_date FROM users WHERE id = ?", (user_id,))
    user = cur.fetchone()
    if not user:
        if not conn_provided:
            conn.close()
        return 0, 0
        
    current = user['streak_current'] or 0
    max_streak = user['streak_max'] or 0
    last_date = user['last_study_date']
    
    new_current = current
    
    if last_date == today_str:
        # Already studied today, streak does not change
        pass
    elif last_date == yesterday_str:
        # Studied yesterday, increment streak
        new_current = current + 1
    else:
        # Gap of more than 1 day (or first study session ever), reset streak to 1
        new_current = 1
        
    new_max = max(new_current, max_streak)
    
    cur.execute("""
        UPDATE users 
        SET streak_current = ?, streak_max = ?, last_study_date = ?
        WHERE id = ?
    """, (new_current, new_max, today_str, user_id))
    
    # Check for streak achievement
    if new_current >= 7:
        cur.execute("INSERT OR IGNORE INTO achievements (user_id, badge_type) VALUES (?, ?)", (user_id, 'streak_7'))
        
    # Check for productivity master (hours studied >= 20, i.e. 72000 seconds)
    cur.execute("SELECT SUM(duration) FROM study_sessions WHERE user_id = ?", (user_id,))
    total_sec = cur.fetchone()[0] or 0
    if total_sec >= 72000:
        cur.execute("INSERT OR IGNORE INTO achievements (user_id, badge_type) VALUES (?, ?)", (user_id, 'productivity_master'))
        
    if not conn_provided:
        conn.commit()
        conn.close()
        
    return new_current, new_max

@tracker_bp.route('/analytics', methods=['GET'])
@login_required
def show_analytics():
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Subject distribution (hours per subject)
    cursor.execute("""
        SELECT s.name, SUM(ss.duration) as dur
        FROM study_sessions ss
        JOIN subjects s ON ss.subject_id = s.id
        WHERE ss.user_id = ? AND ss.end_time IS NOT NULL
        GROUP BY ss.subject_id
    """, (user_id,))
    subject_hours = {row['name']: round(row['dur'] / 3600, 2) for row in cursor.fetchall()}
    
    # 2. Priority breakdown
    cursor.execute("""
        SELECT priority, COUNT(*) as cnt
        FROM subjects
        WHERE user_id = ?
        GROUP BY priority
    """, (user_id,))
    priorities = {row['priority']: row['cnt'] for row in cursor.fetchall()}
    
    # 3. Weekly progress (last 7 days study minutes from daily_stats)
    today = datetime.today()
    last_7_days = [(today - timedelta(days=i)).strftime('%Y-%m-%d') for i in range(6, -1, -1)]
    
    cursor.execute("""
        SELECT date, study_duration, tasks_completed 
        FROM daily_stats 
        WHERE user_id = ? AND date IN (?,?,?,?,?,?,?)
    """, (user_id, *last_7_days))
    
    db_stats = {row['date']: (row['study_duration'], row['tasks_completed']) for row in cursor.fetchall()}
    
    weekly_labels = []
    weekly_duration = []
    weekly_tasks = []
    
    for d in last_7_days:
        dt_parsed = datetime.strptime(d, '%Y-%m-%d')
        weekly_labels.append(dt_parsed.strftime('%a (%m/%d)'))
        dur, tasks = db_stats.get(d, (0, 0))
        weekly_duration.append(dur)
        weekly_tasks.append(tasks)
        
    # 4. Overall stats
    cursor.execute("SELECT SUM(duration) FROM study_sessions WHERE user_id = ?", (user_id,))
    total_duration_sec = cursor.fetchone()[0] or 0
    total_hours = round(total_duration_sec / 3600, 1)
    
    cursor.execute("SELECT COUNT(*) FROM tasks t JOIN subjects s ON t.subject_id = s.id WHERE s.user_id = ? AND t.is_completed = 1", (user_id,))
    total_tasks_completed = cursor.fetchone()[0]
    
    # Active days count
    cursor.execute("SELECT COUNT(DISTINCT date) FROM daily_stats WHERE user_id = ? AND study_duration > 0", (user_id,))
    active_days = cursor.fetchone()[0] or 1
    avg_daily_time = round((total_duration_sec / 60) / active_days, 1)
    
    conn.close()
    
    chart_data = {
        "subject_names": list(subject_hours.keys()),
        "subject_durations": list(subject_hours.values()),
        "priority_labels": ["High", "Medium", "Low"],
        "priority_counts": [priorities.get('H', 0), priorities.get('M', 0), priorities.get('L', 0)],
        "weekly_labels": weekly_labels,
        "weekly_duration": weekly_duration,
        "weekly_tasks": weekly_tasks
    }
    
    return render_template('analytics.html', 
                           chart_data=chart_data,
                           total_hours=total_hours,
                           total_tasks_completed=total_tasks_completed,
                           avg_daily_time=avg_daily_time)

@tracker_bp.route('/tracker', methods=['GET'])
@login_required
def show_tracker():
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get user's subjects
    cursor.execute("SELECT id, name FROM subjects WHERE user_id = ? ORDER BY name ASC", (user_id,))
    subjects = [dict(row) for row in cursor.fetchall()]
    
    # Get recent study sessions (last 10)
    cursor.execute("""
        SELECT ss.*, s.name as subject_name 
        FROM study_sessions ss
        JOIN subjects s ON ss.subject_id = s.id
        WHERE ss.user_id = ? AND ss.end_time IS NOT NULL
        ORDER BY ss.start_time DESC
        LIMIT 10
    """, (user_id,))
    history = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return render_template('tracker.html', subjects=subjects, history=history)

@tracker_bp.route('/tracker/start', methods=['POST'])
@login_required
def start_session():
    user_id = session['user_id']
    subject_id = request.form.get('subject_id')
    
    if not subject_id:
        return jsonify({"success": False, "message": "Subject is required"}), 400
        
    subject_id = int(subject_id)
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Check if there is an active running session
        cursor.execute("SELECT id FROM study_sessions WHERE user_id = ? AND end_time IS NULL", (user_id,))
        active = cursor.fetchone()
        if active:
            return jsonify({"success": False, "message": "A study session is already running!"}), 400
            
        cursor.execute("""
            INSERT INTO study_sessions (user_id, subject_id, start_time, end_time, duration)
            VALUES (?, ?, ?, NULL, 0)
        """, (user_id, subject_id, now_str))
        conn.commit()
        
        session_id = cursor.lastrowid
        session['active_session_id'] = session_id
        session['active_subject_id'] = subject_id
        session['active_start_time'] = now_str
        
        # If subject status was 'Not Started', change it to 'In Progress'
        cursor.execute("SELECT status FROM subjects WHERE id = ?", (subject_id,))
        sub_status = cursor.fetchone()['status']
        if sub_status == 'Not Started':
            cursor.execute("UPDATE subjects SET status = 'In Progress' WHERE id = ?", (subject_id,))
            conn.commit()
            
        return jsonify({"success": True, "start_time": now_str})
    except Exception as e:
        conn.rollback()
        return jsonify({"success": False, "message": str(e)}), 500
    finally:
        conn.close()

@tracker_bp.route('/tracker/end', methods=['POST'])
@login_required
def end_session():
    user_id = session['user_id']
    notes = request.form.get('notes', '').strip()
    
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Find active session
        cursor.execute("SELECT * FROM study_sessions WHERE user_id = ? AND end_time IS NULL", (user_id,))
        active = cursor.fetchone()
        
        if not active:
            return jsonify({"success": False, "message": "No active study session found."}), 400
            
        session_id = active['id']
        start_time_str = active['start_time']
        start_time = datetime.strptime(start_time_str, '%Y-%m-%d %H:%M:%S')
        end_time = datetime.now()
        end_time_str = end_time.strftime('%Y-%m-%d %H:%M:%S')
        
        # Calculate duration in seconds
        duration = int((end_time - start_time).total_seconds())
        if duration < 0:
            duration = 0
            
        # Update study session row
        cursor.execute("""
            UPDATE study_sessions
            SET end_time = ?, duration = ?, notes = ?
            WHERE id = ?
        """, (end_time_str, duration, notes, session_id))
        
        # Update daily stats
        today_str = datetime.today().strftime('%Y-%m-%d')
        duration_min = round(duration / 60)
        cursor.execute("""
            INSERT INTO daily_stats (user_id, date, study_duration)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, date) 
            DO UPDATE SET study_duration = study_duration + ?
        """, (user_id, today_str, duration_min, duration_min))
        
        # Clear Flask active session values
        session.pop('active_session_id', None)
        session.pop('active_subject_id', None)
        session.pop('active_start_time', None)
        
        # Update Streak and check achievements
        new_streak, max_streak = update_streak_and_check_badges(user_id, cursor=cursor)
        
        conn.commit()
        
        # Check reward levels
        reward_level = "Bronze Learner"
        if new_streak >= 30:
            reward_level = "Study Warrior"
        elif new_streak >= 15:
            reward_level = "Gold Learner"
        elif new_streak >= 7:
            reward_level = "Silver Learner"
            
        return jsonify({
            "success": True, 
            "duration": duration,
            "streak_current": new_streak,
            "reward_level": reward_level
        })
    except Exception as e:
        conn.rollback()
        return jsonify({"success": False, "message": str(e)}), 500
    finally:
        conn.close()

@tracker_bp.route('/tracker/status', methods=['GET'])
@login_required
def get_tracker_status():
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT ss.*, s.name as subject_name 
        FROM study_sessions ss
        JOIN subjects s ON ss.subject_id = s.id
        WHERE ss.user_id = ? AND ss.end_time IS NULL
    """, (user_id,))
    active = cursor.fetchone()
    conn.close()
    
    if active:
        start_time_str = active['start_time']
        start_time = datetime.strptime(start_time_str, '%Y-%m-%d %H:%M:%S')
        elapsed = int((datetime.now() - start_time).total_seconds())
        return jsonify({
            "active": True,
            "subject_name": active['subject_name'],
            "start_time": start_time_str,
            "elapsed": elapsed
        })
    else:
        return jsonify({"active": False})

@tracker_bp.route('/achievements', methods=['GET'])
@login_required
def list_achievements():
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get all earned achievements
    cursor.execute("SELECT badge_type, earned_at FROM achievements WHERE user_id = ?", (user_id,))
    earned_rows = cursor.fetchall()
    earned = {row['badge_type']: row['earned_at'] for row in earned_rows}
    
    # Get statistics for display
    cursor.execute("SELECT COUNT(*) FROM tasks t JOIN subjects s ON t.subject_id = s.id WHERE s.user_id = ? AND t.is_completed = 1", (user_id,))
    completed_tasks = cursor.fetchone()[0]
    
    cursor.execute("SELECT SUM(duration) FROM study_sessions WHERE user_id = ?", (user_id,))
    total_duration_sec = cursor.fetchone()[0] or 0
    total_hours = round(total_duration_sec / 3600, 1)
    
    cursor.execute("SELECT streak_current, streak_max FROM users WHERE id = ?", (user_id,))
    user_row = cursor.fetchone()
    current_streak = user_row['streak_current'] or 0
    max_streak = user_row['streak_max'] or 0
    
    conn.close()
    
    # Badge catalog with definitions
    all_badges = [
        {
            "id": "first_plan",
            "name": "First Study Plan",
            "description": "Unlock this by adding your first subject to StudyPilot.",
            "icon": "fa-calendar-check",
            "color": "badge-primary"
        },
        {
            "id": "streak_7",
            "name": "7-Day Streak",
            "description": "Unlock this by maintaining a consecutive study streak of 7 days.",
            "icon": "fa-fire",
            "color": "badge-warning"
        },
        {
            "id": "tasks_30",
            "name": "30 Tasks Completed",
            "description": "Unlock this by marking 30 tasks as completed.",
            "icon": "fa-list-check",
            "color": "badge-info"
        },
        {
            "id": "exam_crusher",
            "name": "Exam Crusher",
            "description": "Unlock this by completing all tasks and marking a subject as 'Completed'.",
            "icon": "fa-award",
            "color": "badge-success"
        },
        {
            "id": "productivity_master",
            "name": "Productivity Master",
            "description": "Unlock this by logging a total of 20 hours of study time.",
            "icon": "fa-crown",
            "color": "badge-danger"
        }
    ]
    
    for b in all_badges:
        b['unlocked'] = b['id'] in earned
        b['earned_at'] = earned.get(b['id'])
        
    return render_template('achievements.html', 
                           badges=all_badges, 
                           completed_tasks=completed_tasks, 
                           total_hours=total_hours, 
                           current_streak=current_streak, 
                           max_streak=max_streak)

# --- Export Routes ---

@tracker_bp.route('/export/csv', methods=['GET'])
@login_required
def export_csv():
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Fetch subjects with completed/total tasks
    cursor.execute("""
        SELECT s.*, 
               (SELECT COUNT(*) FROM tasks WHERE subject_id = s.id) as total_tasks,
               (SELECT COUNT(*) FROM tasks WHERE subject_id = s.id AND is_completed = 1) as completed_tasks,
               (SELECT SUM(duration) FROM study_sessions WHERE subject_id = s.id) as total_duration
        FROM subjects s
        WHERE s.user_id = ?
    """, (user_id,))
    subjects = cursor.fetchall()
    conn.close()
    
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(['Subject Name', 'Priority', 'Difficulty', 'Estimated Hours', 'Status', 'Exam Date', 'Completed Tasks', 'Total Tasks', 'Completion %', 'Study Time Logged (Hours)'])
    
    for s in subjects:
        total = s['total_tasks']
        completed = s['completed_tasks']
        comp_pct = round((completed / total) * 100) if total > 0 else (100 if s['status'] == 'Completed' else 0)
        hours = round((s['total_duration'] or 0) / 3600, 2)
        cw.writerow([
            s['name'], 
            s['priority'], 
            s['difficulty'], 
            s['estimated_hours'], 
            s['status'], 
            s['exam_date'], 
            completed, 
            total, 
            f"{comp_pct}%", 
            hours
        ])
        
    output = make_response(si.getvalue())
    output.headers["Content-Disposition"] = "attachment; filename=studypilot_progress_report.csv"
    output.headers["Content-type"] = "text/csv"
    return output

@tracker_bp.route('/export/pdf', methods=['GET'])
@login_required
def export_pdf():
    user_id = session['user_id']
    user_name = session['user_name']
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get subjects list
    cursor.execute("""
        SELECT s.*, 
               (SELECT COUNT(*) FROM tasks WHERE subject_id = s.id) as total_tasks,
               (SELECT COUNT(*) FROM tasks WHERE subject_id = s.id AND is_completed = 1) as completed_tasks,
               (SELECT SUM(duration) FROM study_sessions WHERE subject_id = s.id) as total_duration
        FROM subjects s
        WHERE s.user_id = ?
    """, (user_id,))
    subjects = [dict(row) for row in cursor.fetchall()]
    
    # Get user streak and badges
    cursor.execute("SELECT streak_current, streak_max FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    
    cursor.execute("SELECT badge_type FROM achievements WHERE user_id = ?", (user_id,))
    badges = [row['badge_type'] for row in cursor.fetchall()]
    
    conn.close()
    
    # Setup PDF document
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, 
        pagesize=letter, 
        rightMargin=40, 
        leftMargin=40, 
        topMargin=40, 
        bottomMargin=40
    )
    
    story = []
    styles = getSampleStyleSheet()
    
    # Custom Palette
    c_primary = colors.HexColor("#6366f1")
    c_dark = colors.HexColor("#1e293b")
    c_light_gray = colors.HexColor("#f8fafc")
    c_border = colors.HexColor("#e2e8f0")
    
    # Custom Paragraph Styles
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontSize=24,
        leading=28,
        textColor=c_primary,
        spaceAfter=15
    )
    
    h2_style = ParagraphStyle(
        'DocH2',
        parent=styles['Heading2'],
        fontSize=16,
        leading=20,
        textColor=c_dark,
        spaceBefore=15,
        spaceAfter=10,
        keepWithNext=True
    )
    
    body_style = ParagraphStyle(
        'DocBody',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=c_dark,
        spaceAfter=8
    )
    
    header_style = ParagraphStyle(
        'DocHeader',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=colors.white,
        fontName='Helvetica-Bold'
    )
    
    # Header Section
    story.append(Paragraph("📚 StudyPilot AI v2 - Personal Study Plan", title_style))
    story.append(Paragraph(f"<b>Student:</b> {user_name} | <b>Date:</b> {datetime.today().strftime('%B %d, %Y')}", body_style))
    story.append(Paragraph(f"<b>Current Streak:</b> {user['streak_current'] or 0} Days | <b>Max Streak:</b> {user['streak_max'] or 0} Days", body_style))
    story.append(Paragraph(f"<b>Unlocked Badges:</b> {', '.join([b.replace('_', ' ').title() for b in badges]) if badges else 'None'}", body_style))
    story.append(Spacer(1, 15))
    
    # Subjects Table
    story.append(Paragraph("📊 Subject Progress Summary", h2_style))
    
    table_data = [[
        Paragraph("Subject", header_style), 
        Paragraph("Priority", header_style), 
        Paragraph("Difficulty", header_style), 
        Paragraph("Tasks Done", header_style), 
        Paragraph("Hours Logged", header_style), 
        Paragraph("Status", header_style)
    ]]
    
    for s in subjects:
        total = s['total_tasks']
        completed = s['completed_tasks']
        pct = round((completed / total) * 100) if total > 0 else (100 if s['status'] == 'Completed' else 0)
        hours = round((s['total_duration'] or 0) / 3600, 1)
        
        table_data.append([
            Paragraph(s['name'], body_style),
            Paragraph(s['priority'], body_style),
            Paragraph(s['difficulty'], body_style),
            Paragraph(f"{completed}/{total} ({pct}%)", body_style),
            Paragraph(f"{hours}h", body_style),
            Paragraph(s['status'], body_style)
        ])
        
    t = Table(table_data, colWidths=[120, 50, 70, 100, 80, 100])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), c_primary),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, c_light_gray]),
        ('GRID', (0,0), (-1,-1), 0.5, c_border),
    ]))
    story.append(t)
    story.append(Spacer(1, 15))
    
    # Recommendation Section
    story.append(Paragraph("💡 Recommendation Engine Output", h2_style))
    
    recs_found = False
    for s in subjects:
        total = s['total_tasks']
        completed = s['completed_tasks']
        pct = round((completed / total) * 100) if total > 0 else (100 if s['status'] == 'Completed' else 0)
        
        # Recommendations logic
        if s['status'] != 'Completed':
            if s['priority'] == 'H' and pct < 50:
                story.append(Paragraph(f"• <b>Urgent:</b> Focus on <b>{s['name']}</b>. It is high priority and less than 50% completed ({pct}%).", body_style))
                recs_found = True
            elif s['exam_date']:
                ed = datetime.strptime(s['exam_date'], '%Y-%m-%d')
                days_left = (ed - datetime.today()).days
                if 0 <= days_left <= 7 and pct < 80:
                    story.append(Paragraph(f"• <b>Urgent:</b> Exam for <b>{s['name']}</b> is in {days_left} days! Completion is only at {pct}%. Prepare now.", body_style))
                    recs_found = True
                    
    if not recs_found:
        story.append(Paragraph("• Everything looks on track! Maintain your current study routine and daily streaks.", body_style))
        
    story.append(Spacer(1, 15))
    
    # Automatic study plan allocation section
    story.append(Paragraph("📅 AI Generated Study Plan", h2_style))
    story.append(Paragraph("Calculated dynamic allocation based on subject weight and days remaining:", body_style))
    
    # Dynamic calculation
    plan_list = []
    total_weight = 0
    weights = {'H': 3, 'M': 2, 'L': 1}
    active_subjects = [s for s in subjects if s['status'] != 'Completed']
    
    for s in active_subjects:
        weight = weights.get(s['priority'], 1)
        # Add difficulty weight
        diff_weight = 3 if s['difficulty'] == 'Hard' else (2 if s['difficulty'] == 'Medium' else 1)
        total_weight += (weight + diff_weight)
        
    if active_subjects:
        # Today's Plan (allocate relative hours out of 4 hours)
        story.append(Paragraph("<b>Today's Block:</b>", h2_style))
        allocated_today = 0
        for s in active_subjects:
            weight = weights.get(s['priority'], 1)
            diff_weight = 3 if s['difficulty'] == 'Hard' else (2 if s['difficulty'] == 'Medium' else 1)
            share = (weight + diff_weight) / total_weight
            hours = round(share * 4, 1)
            if hours > 0:
                story.append(Paragraph(f"- <b>{s['name']}</b>: {hours} hours", body_style))
                allocated_today += hours
                
        # Tomorrow's Block (alternate allocation order slightly)
        story.append(Spacer(1, 5))
        story.append(Paragraph("<b>Tomorrow's Block:</b>", h2_style))
        for s in reversed(active_subjects):
            weight = weights.get(s['priority'], 1)
            diff_weight = 3 if s['difficulty'] == 'Hard' else (2 if s['difficulty'] == 'Medium' else 1)
            share = (weight + diff_weight) / total_weight
            hours = round(share * 4, 1)
            if hours > 0:
                story.append(Paragraph(f"- <b>{s['name']}</b>: {hours} hours", body_style))
    else:
        story.append(Paragraph("- No active subjects found. Add a subject or mark completed ones as in progress to generate a daily study plan.", body_style))

    # Build PDF
    doc.build(story)
    buffer.seek(0)
    
    response = make_response(buffer.getvalue())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'attachment; filename=studypilot_plan_{user_name.replace(" ", "_")}.pdf'
    return response
