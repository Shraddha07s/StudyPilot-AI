# StudyPilot AI v2 📚

StudyPilot AI v2 is a Full-Stack Intelligent Study Planning and Academic Productivity Platform built using Python, Flask, and SQLite. It helps students plan their syllabus, track study sessions, monitor exam deadlines, and leverage a rule-based AI Coach Assistant to optimize their daily studies.

---

## Features

1. **Modern Glassmorphic UI**: Interactive light/dark mode, dynamic sidebar navigation, and layout animations.
2. **User Authentication**: Secure signup, login, password hashing, and session management.
3. **Subject & Topic Management**: Custom subjects with priority (High, Medium, Low), difficulty levels, and estimated hours.
4. **Hierarchical Task Tracker**: Syllabus breakdown into sub-topics and checkable tasks.
5. **Study Session Tracker**: Real-time study tracker with elapsed timer state persistence across page refreshes.
6. **Built-in Pomodoro Timer**: Work blocks (25m) and break cycles (5m) utilizing native browser Web Audio API synthesizers.
7. **Daily Study Streak**: consecutive study day counts, fire icons, and rank rewards.
8. **Gamified Achievements**: Unlocked badges (e.g. Exam Crusher, Productivity Master).
9. **Interactive Charts**: Chart.js analytics for study hours, weekly progression, and subject distributions.
10. **Smart Recommendation Engine**: Context-based study alerts pointing out lagging subjects.
11. **Automatic Daily Scheduler**: Proportional scheduling of study blocks for Today and Tomorrow.
12. **AI Coach Assistant**: Responsive coach chat widget available site-wide.
13. **Data Exports**: Download PDF study plans (via ReportLab) and CSV progress reports.
14. **System Admin Panel**: Restrictive dashboard to review aggregates, promote administrators, and delete users.

---

## Folder Structure

```
StudyPilot-AI/
├── app.py                  # Main entry point & Flask configurations
├── database.py             # Database creation, schema, & connections
├── requirements.txt        # Package dependencies
├── verify_app.py           # Automated unit testing suite
├── README.md               # Documentation & guides
├── routes/
│   ├── auth.py             # Signup, login, & session management
│   ├── subjects.py         # Subjects, tasks, notes, & resource library CRUD
│   ├── tracker.py          # Session tracking, Pomodoro, exports, & analytics
│   ├── admin.py            # User deletion & admin dashboard metrics
│   └── ai.py               # Local AI Coach Assistant response logic
├── static/
│   ├── style.css           # Custom Glassmorphism CSS layout & colors
│   ├── app.js              # Theme switcher, timers sync, & AI chat requests
│   └── pomodoro.js         # Pomodoro timers & Web Audio click buzzers
└── templates/
    ├── base.html           # Main template with sidebar & floating assistant
    ├── index.html          # Landing welcome page
    ├── dashboard.html      # Overview panel, countdowns, & study schedule
    ├── subjects.html       # Subjects grids & CRUD modals
    ├── tasks.html          # Sub-topic accordions & AJAX checkbox toggles
    ├── notes.html          # Dual tab notes editor & reference library bookmarks
    ├── tracker.html        # Timer stopwatch & Pomodoro block interface
    ├── analytics.html      # Chart.js visual canvas cards
    ├── achievements.html   # Badges grid showing locked/unlocked statuses
    ├── admin.html          # Aggregates, directory table, & delete controls
    └── auth/
        ├── login.html      # Sign in form card
        └── register.html   # Create account form card
```

---

## Local Installation

1. **Clone the Repository**:
   ```bash
   git clone https://github.com/Shraddha07s/StudyPilot-AI.git
   cd StudyPilot-AI
   ```

2. **Set up Virtual Environment**:
   ```bash
   python -m venv venv
   # On Windows:
   venv\Scripts\activate
   # On MacOS/Linux:
   source venv/bin/activate
   ```

3. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Initialize Database**:
   ```bash
   python database.py
   ```

5. **Start Flask Server**:
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000/` in your browser.

---

## Roles and Access

- The first user to sign up is automatically assigned the **Admin** role.
- Alternatively, signing up with the email `admin@studypilot.ai` grants administrator privileges.
- Admin users can click the "Admin Panel" link in the sidebar to view global analytics and manage registered users.

---

## Running Tests

To run the automated suite testing authentication, database CRUD, active trackers, reports, exports, and AI replies:
```bash
python verify_app.py
```

---

## Deployment Guide

### 1. Render (Backend + Database)
Render supports Flask applications out-of-the-box:
1. Connect your GitHub repository to Render.
2. Create a new **Web Service**.
3. Select **Python 3** environment.
4. Set **Build Command**:
   ```bash
   pip install -r requirements.txt
   ```
5. Set **Start Command**:
   ```bash
   gunicorn app:app
   ```
   *(Note: You will need to add `gunicorn` to `requirements.txt` or run `pip install gunicorn` in your build environment).*
6. Under **Environment Variables**, add:
   - `PYTHON_VERSION`: `3.13.7` (or similar)
   - `FLASK_ENV`: `production`
7. Click Deploy. SQLite is local to the server disc; for multi-instance persistent environments, you can link a PostgreSQL instance and configure DB connection variables.

### 2. Railway
1. Sign up on Railway and connect your GitHub account.
2. Select **New Project** -> **Deploy from GitHub repo**.
3. Railway automatically detects Python, installs packages, and runs Gunicorn.
4. Set environment variable `PORT` to `8080` or let Railway assign it.

### 3. Vercel (Frontend Hosting / Serverless)
To deploy Flask on Vercel as a Serverless function:
1. Create a `vercel.json` file in the root:
   ```json
   {
     "rewrites": [
       { "source": "/(.*)", "destination": "app.py" }
     ],
     "builds": [
       { "src": "app.py", "use": "@vercel/python" }
     ]
   }
   ```
2. Run `vercel` in your CLI to deploy. Vercel will install dependencies from `requirements.txt` and launch Flask serverless instances.
