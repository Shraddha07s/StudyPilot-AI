from flask import Flask, render_template, request
from datetime import datetime
import sqlite3

app = Flask(__name__)

@app.route("/", methods=["GET", "POST"])
def home():

    if request.method == "POST":

        # --------------------------
        # Get Form Data
        # --------------------------

        name = request.form["name"]
        semester = request.form["semester"]
        subjects = request.form["subjects"]
        exam_date = request.form["exam_date"]

        # --------------------------
        # Calculate Days Remaining
        # --------------------------

        today = datetime.today()

        exam = datetime.strptime(
            exam_date,
            "%Y-%m-%d"
        )

        days_remaining = (
            exam - today
        ).days

        if days_remaining < 0:
            return "Exam date has already passed!"

        # --------------------------
        # Convert Subjects to List
        # --------------------------

        subject_list = subjects.split("\n")

        subject_list = [
            s.strip()
            for s in subject_list
            if s.strip()
        ]

        total_subjects = len(subject_list)

        # --------------------------
        # Priority Weights
        # --------------------------

        weights = {
            "H": 3,
            "M": 2,
            "L": 1
        }

        parsed_subjects = []

        total_weight = 0

        # --------------------------
        # Parse Subjects
        # --------------------------

        for subject in subject_list:

            parts = subject.split("-")

            subject_name = parts[0].strip()

            if len(parts) > 1:
                priority = parts[1].strip().upper()
            else:
                priority = "L"

            weight = weights.get(
                priority,
                1
            )

            total_weight += weight

            parsed_subjects.append(
                (
                    subject_name,
                    priority,
                    weight
                )
            )

        # --------------------------
        # Generate Study Plan
        # --------------------------

        plan = []

        for (
            subject_name,
            priority,
            weight
        ) in parsed_subjects:

            allocated_days = round(
                (
                    weight
                    / total_weight
                )
                * days_remaining
            )

            plan.append(
                f"{subject_name} ({priority}) → {allocated_days} days"
            )

        # --------------------------
        # Analytics
        # --------------------------

        high_count = 0
        medium_count = 0
        low_count = 0

        for _, priority, _ in parsed_subjects:

            if priority == "H":
                high_count += 1

            elif priority == "M":
                medium_count += 1

            else:
                low_count += 1

        average_days = round(
            days_remaining /
            total_subjects,
            2
        )

        # --------------------------
        # Save to Database
        # --------------------------

        conn = sqlite3.connect(
            "database.db"
        )

        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO students
            (
                name,
                semester,
                exam_date,
                days_remaining
            )

            VALUES
            (?, ?, ?, ?)
            """,
            (
                name,
                semester,
                exam_date,
                days_remaining
            )
        )

        conn.commit()
        conn.close()

        # --------------------------
        # Render Dashboard
        # --------------------------

        return render_template(
            "dashboard.html",

            name=name,

            semester=semester,

            days_remaining=days_remaining,

            total_subjects=total_subjects,

            high_count=high_count,

            medium_count=medium_count,

            low_count=low_count,

            average_days=average_days,

            plan=plan
        )

    return render_template(
        "index.html"
    )


if __name__ == "__main__":
    app.run(
        debug=True
    )