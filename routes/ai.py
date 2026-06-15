from flask import Blueprint, request, jsonify, session
from database import get_db_connection
from routes.auth import login_required
from datetime import datetime
import re

ai_bp = Blueprint('ai', __name__)

@ai_bp.route('/ai/chat', methods=['POST'])
@login_required
def chat():
    user_id = session['user_id']
    user_name = session['user_name']
    data = request.get_json() or {}
    message = data.get('message', '').strip().lower()

    if not message:
        return jsonify({"reply": "Hello! I am your StudyPilot Coach. How can I help you optimize your studies today?"})

    # Fetch context data from database
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Subjects
    cursor.execute("""
        SELECT s.*, 
               (SELECT COUNT(*) FROM tasks WHERE subject_id = s.id) as total_tasks,
               (SELECT COUNT(*) FROM tasks WHERE subject_id = s.id AND is_completed = 1) as completed_tasks
        FROM subjects s
        WHERE s.user_id = ?
    """, (user_id,))
    subjects = [dict(row) for row in cursor.fetchall()]
    
    # 2. User info (streak)
    cursor.execute("SELECT streak_current, streak_max FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    
    # 3. Achievements
    cursor.execute("SELECT badge_type FROM achievements WHERE user_id = ?", (user_id,))
    badges = [row['badge_type'] for row in cursor.fetchall()]

    # 4. Total hours
    cursor.execute("SELECT SUM(duration) FROM study_sessions WHERE user_id = ?", (user_id,))
    total_sec = cursor.fetchone()[0] or 0
    total_hours = round(total_sec / 3600, 1)

    conn.close()

    # Rule-Based Semantic Router
    reply = ""

    # Keywords for Priorities / What to Study Today
    if any(k in message for k in ["study today", "what to study", "which subject", "what should i study", "study plan", "schedule"]):
        active_subjects = [s for s in subjects if s['status'] != 'Completed']
        if not active_subjects:
            reply = "You don't have any active subjects right now! Add some subjects in the Subject Management page, and I will generate a personalized daily schedule for you."
        else:
            # Sort active subjects by priority (H=3, M=2, L=1) and completion pct ascending
            def sort_key(s):
                p_val = 3 if s['priority'] == 'H' else (2 if s['priority'] == 'M' else 1)
                total = s['total_tasks']
                pct = (s['completed_tasks'] / total * 100) if total > 0 else 0
                return (-p_val, pct)
            
            sorted_subs = sorted(active_subjects, key=sort_key)
            focus_sub = sorted_subs[0]
            
            total_tasks = focus_sub['total_tasks']
            comp = focus_sub['completed_tasks']
            pct = round((comp / total_tasks * 100) if total_tasks > 0 else 0)
            
            reply = f"Today, I highly recommend focusing on <b>{focus_sub['name']}</b>. It is marked as <b>{focus_sub['priority']} Priority</b> and is currently only <b>{pct}% complete</b> ({comp} of {total_tasks} tasks done).<br><br>"
            
            # Suggest study plan blocks
            reply += "Here is your suggested study block for today:<br>"
            if len(sorted_subs) >= 2:
                reply += f"1. <b>{sorted_subs[0]['name']}</b>: 2.5 Hours (Focus on remaining topics)<br>"
                reply += f"2. <b>{sorted_subs[1]['name']}</b>: 1.5 Hours (Review session)<br>"
            else:
                reply += f"1. <b>{focus_sub['name']}</b>: 3 Hours (Break down remaining tasks)<br>"
                
            reply += "<br>You can start a session directly in the dashboard using the Study Tracker!"

    # Keywords for Streak
    elif any(k in message for k in ["streak", "consecutive", "days in a row", "fire"]):
        current_streak = user['streak_current'] or 0
        max_streak = user['streak_max'] or 0
        
        reply = f"🔥 Your current study streak is <b>{current_streak} days</b> (Max Streak: {max_streak} days). "
        
        # Reward level recommendations
        if current_streak == 0:
            reply += "Start a study session today to start your streak and unlock the <b>Bronze Learner</b> level!"
        elif current_streak < 3:
            reply += f"You are {3 - current_streak} days away from becoming a <b>Bronze Learner</b>! Keep it up!"
        elif current_streak < 7:
            reply += f"You are a <b>Bronze Learner</b>! Only {7 - current_streak} more consecutive days to reach <b>Silver Learner</b>."
        elif current_streak < 15:
            reply += f"Outstanding! You are a <b>Silver Learner</b>. Only {15 - current_streak} more days to become a <b>Gold Learner</b>."
        elif current_streak < 30:
            reply += f"Incredible commitment! You are a <b>Gold Learner</b>. Maintain it for {30 - current_streak} more days to claim the ultimate title: <b>Study Warrior</b>!"
        else:
            reply += "Incredible! You are a <b>Study Warrior</b>! You have reached the highest streak tier. Protect your streak at all costs!"

    # Keywords for Exam Countdown
    elif any(k in message for k in ["exam", "test", "countdown", "deadline", "date"]):
        exams = [s for s in subjects if s['exam_date']]
        if not exams:
            reply = "You haven't set any exam dates yet! Go to Subjects, edit a subject, and add an exam date to enable countdown calculations."
        else:
            exams_sorted = sorted(exams, key=lambda x: x['exam_date'])
            reply = "Here are your upcoming exam countdowns:<br><br>"
            for e in exams_sorted:
                ed = datetime.strptime(e['exam_date'], '%Y-%m-%d')
                days_left = (ed - datetime.today()).days
                
                status_text = ""
                if days_left < 0:
                    status_text = "Passed"
                elif days_left == 0:
                    status_text = "<b>TODAY!</b>"
                elif days_left <= 7:
                    status_text = f"<b>{days_left} days left</b> (URGENT!)"
                else:
                    status_text = f"{days_left} days left"
                    
                total = e['total_tasks']
                comp = e['completed_tasks']
                pct = round((comp / total * 100) if total > 0 else 0)
                
                reply += f"• <b>{e['name']} Exam:</b> {e['exam_date']} ({status_text}) | Progress: {pct}% complete.<br>"

    # Keywords for Achievements
    elif any(k in message for k in ["badge", "achievement", "award", "crown"]):
        all_badge_count = len(badges)
        reply = f"🏆 You have unlocked <b>{all_badge_count} of 5</b> achievements:<br>"
        
        badge_list = {
            "first_plan": "First Study Plan (Added a subject)",
            "streak_7": "7-Day Streak (Maintained streak)",
            "tasks_30": "30 Tasks Completed (Productivity check)",
            "exam_crusher": "Exam Crusher (Completed a subject)",
            "productivity_master": "Productivity Master (Logged 20 hours)"
        }
        
        for b_id, b_name in badge_list.items():
            if b_id in badges:
                reply += f"✅ <b>{b_name}</b> - Unlocked!<br>"
            else:
                reply += f"🔒 <b>{b_name}</b> - Locked<br>"
                
        reply += "<br>Keep completing tasks and logging study sessions to unlock them all!"

    # Keywords for Progress & Hours
    elif any(k in message for k in ["progress", "stats", "hours", "completion", "how am i doing"]):
        total_tasks = sum(s['total_tasks'] for s in subjects)
        total_comp = sum(s['completed_tasks'] for s in subjects)
        comp_pct = round((total_comp / total_tasks * 100) if total_tasks > 0 else 0)
        
        reply = f"📊 <b>Your Academic Progress Summary:</b><br>"
        reply += f"- Total Subjects: <b>{len(subjects)}</b><br>"
        reply += f"- Tasks Completed: <b>{total_comp} / {total_tasks}</b> ({comp_pct}%)<br>"
        reply += f"- Study Time Logged: <b>{total_hours} Hours</b><br>"
        reply += f"- Active Streak: <b>{user['streak_current'] or 0} Days</b><br><br>"
        
        if comp_pct >= 80:
            reply += "You are performing exceptionally! Keep up this high standard."
        elif comp_pct >= 50:
            reply += "You are making steady progress. Let's aim to clear out some more topics today!"
        else:
            reply += "Let's push to raise that completion percentage. Try scheduling a focused session today."

    # Keywords for Notes & Resources
    elif any(k in message for k in ["note", "resource", "youtube", "pdf", "documentation", "link"]):
        reply = "📝 You can manage all your study notes and bookmark learning resources (YouTube videos, PDFs, and documentation links) subject-wise in the <b>Notes & Resources</b> tab. This keeps all your reference material linked directly to your exam preparations!"

    # Keywords for Motivation
    elif any(k in message for k in ["lazy", "motivation", "procrastinate", "tired", "sleepy", "hard", "stuck"]):
        reply = "💡 <i>'Action precedes motivation.'</i> When you feel lazy or overwhelmed, don't focus on the entire study plan. Focus on doing just <b>one small thing</b>.<br><br>"
        reply += "Here is my recommendation: Open the Pomodoro timer in the Study Tracker, set a timer for <b>25 minutes</b>, choose your subject, and commit to studying for *only* 25 minutes. Once you start, momentum will take over. I believe in you, let's start now!"

    # Greetings
    elif any(k in message for k in ["hello", "hi", "hey", "greetings", "yo"]):
        reply = f"Hi {user_name}! I am your StudyPilot Coach. I track your studies and help you stay productive.<br><br>"
        reply += "You can ask me things like:<br>"
        reply += "• <i>'What should I study today?'</i><br>"
        reply += "• <i>'Show my exam countdowns'</i><br>"
        reply += "• <i>'How is my progress?'</i><br>"
        reply += "• <i>'Check my streak'</i><br>"
        reply += "• <i>'Show my badges'</i>"

    # Fallback
    else:
        # Check if they have high priority subjects lacking progress
        urgent_list = [s for s in subjects if s['priority'] == 'H' and s['status'] != 'Completed']
        if urgent_list:
            reply = f"I am here to support you! Looking at your subjects, you have urgent work in <b>{urgent_list[0]['name']}</b> (High Priority). Would you like me to map out a study plan for it today? You can also ask me about your streaks, exam countdowns, or ask for motivational tips!"
        else:
            reply = f"I hear you! As your study assistant, I can analyze your progress, recommend what subjects to focus on, calculate exam countdowns, or keep you motivated. Try asking <b>'What should I study today?'</b> or <b>'Show my stats'</b> to get started!"

    return jsonify({"reply": reply})
