import os
import re
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFProtect
from mysql.connector import IntegrityError
from dotenv import load_dotenv
import requests
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db


app = Flask(__name__)
load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")
secret_key = os.getenv("SECRET_KEY")

if not secret_key:
    raise RuntimeError("SECRET_KEY is missing from the CodeArena .env file")

app.config["SECRET_KEY"] = secret_key
CSRFProtect(app)


def execute_judge0(code, custom_input):
    judge0_url = os.getenv("JUDGE0_API_URL", "").strip().rstrip("/")
    if not judge0_url:
        return None, "Judge0 is not configured. Set JUDGE0_API_URL in .env."

    headers = {"Content-Type": "application/json"}
    api_key = os.getenv("JUDGE0_API_KEY", "").strip()
    api_host = os.getenv("JUDGE0_API_HOST", "").strip()
    if api_key:
        headers["X-RapidAPI-Key"] = api_key
    if api_host:
        headers["X-RapidAPI-Host"] = api_host

    try:
        response = requests.post(
            judge0_url + "/submissions",
            json={
                "source_code": code,
                "language_id": 71,
                "stdin": custom_input
            },
            headers=headers,
            params={"base64_encoded": "false", "wait": "true"},
            timeout=15
        )
        response.raise_for_status()
        return response.json(), None
    except requests.exceptions.Timeout:
        return None, "Judge0 request timed out. Please try again."
    except requests.exceptions.RequestException:
        return None, "Unable to contact Judge0. Please check the API configuration."
    except ValueError:
        return None, "Judge0 returned an invalid response."


@app.route("/run-code", methods=["POST"])
def run_code():
    if "user_id" not in session:
        return redirect(url_for("login"))

    code = request.form.get("code", "")
    custom_input = request.form.get("custom_input", "")
    level_id = request.form.get("level_id", type=int)

    if not code:
        flash("Please enter Python code.")
        return redirect(url_for("coding", level_id=level_id) if level_id else url_for("levels"))

    result, api_error = execute_judge0(code, custom_input)
    if api_error:
        flash(api_error)
        return redirect(url_for("coding", level_id=level_id) if level_id else url_for("levels"))

    status = result.get("status") or {}
    flash_data = {
        "output": result.get("stdout") or "",
        "compile_output": result.get("compile_output") or "",
        "stderr": result.get("stderr") or "",
        "status": status.get("description", "Unknown")
    }
    session["run_code_result"] = flash_data
    return redirect(url_for("coding", level_id=level_id) if level_id else url_for("levels"))


def normalize_output(output):
    if not output:
        return ""
    lines = output.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(line.rstrip() for line in lines)


@app.route("/submit-code", methods=["POST"])
def submit_code():
    if "user_id" not in session:
        return redirect(url_for("login"))

    code = request.form.get("code", "")
    problem_id = request.form.get("problem_id", type=int)

    if not code:
        flash("Please enter Python code.")
        return redirect(url_for("levels"))
    if not problem_id:
        flash("Problem not found.")
        return redirect(url_for("levels"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()

        cursor.execute(
            "SELECT p.id, p.level_id "
            "FROM problems p "
            "JOIN user_progress up ON up.level_id = p.level_id "
            "WHERE p.id = %s AND up.user_id = %s "
            "AND up.status IN ('Unlocked', 'Completed')",
            (problem_id, session["user_id"])
        )
        problem = cursor.fetchone()

        if not problem:
            flash("You do not have access to this problem.")
            return redirect(url_for("levels"))

        level_id = problem[1]

        cursor.execute(
            "SELECT input_data, expected_output "
            "FROM test_cases WHERE problem_id = %s",
            (problem_id,)
        )
        test_cases = cursor.fetchall()

        if not test_cases:
            flash("No test cases are available for this problem.")
            return redirect(url_for("coding", level_id=level_id))

        passed = 0
        submission_status = "Accepted"
        api_error = None

        for input_data, expected_output in test_cases:
            result, error = execute_judge0(code, input_data)
            if error:
                api_error = error
                break

            status = result.get("status") or {}
            status_id = status.get("id")
            status_description = status.get("description", "")

            if status_id == 6 or result.get("compile_output"):
                submission_status = "Syntax Error"
                break
            if status_id == 5 or "Time Limit" in status_description:
                submission_status = "Time Limit Exceeded"
                break
            if status_id in (7, 8, 9, 10, 11, 12) or result.get("stderr"):
                submission_status = "Runtime Error"
                break

            actual_output = normalize_output(result.get("stdout") or "")
            expected_output = normalize_output(expected_output)
            if actual_output == expected_output:
                passed += 1
            else:
                submission_status = "Wrong Answer"

        if api_error:
            flash(api_error)
            return redirect(url_for("coding", level_id=level_id))

        if submission_status == "Wrong Answer" and passed == len(test_cases):
            submission_status = "Wrong Answer"

        cursor.execute(
            "SELECT COUNT(*) FROM submissions "
            "WHERE user_id = %s AND problem_id = %s",
            (session["user_id"], problem_id)
        )
        attempt_number = cursor.fetchone()[0] + 1

        cursor.execute(
            "INSERT INTO submissions "
            "(user_id, problem_id, match_id, code, language, attempt_number, "
            "status, passed_test_cases, total_test_cases, points) "
            "VALUES (%s, %s, NULL, %s, 'Python', %s, %s, %s, %s, 0)",
            (
                session["user_id"],
                problem_id,
                code,
                attempt_number,
                submission_status,
                passed,
                len(test_cases)
            )
        )
        db.commit()

        session["submission_result"] = {
            "status": submission_status,
            "passed": passed,
            "total": len(test_cases),
            "attempt": attempt_number
        }
        return redirect(url_for("coding", level_id=level_id))

    except IntegrityError:
        if db:
            db.rollback()
        flash("Unable to save the submission.")
        return redirect(url_for("levels"))

    except Exception:
        if db:
            db.rollback()
        flash("Unable to submit the code.")
        return redirect(url_for("levels"))

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = " ".join(request.form.get("name", "").split())
    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not name or not username or not email or not password or not confirm_password:
        flash("All fields are required.")
        return render_template("register.html")

    if len(name) > 100:
        flash("Full name must be 100 characters or fewer.")
        return render_template("register.html")

    if len(username) > 50:
        flash("Username must be 50 characters or fewer.")
        return render_template("register.html")

    if len(email) > 150:
        flash("Email address must be 150 characters or fewer.")
        return render_template("register.html")

    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        flash("Enter a valid email address.")
        return render_template("register.html")

    if len(password) < 8:
        flash("Password must contain at least 8 characters.")
        return render_template("register.html")

    if password != confirm_password:
        flash("Password and confirm password must match.")
        return render_template("register.html")

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()

        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            flash("Username is already registered.")
            return render_template("register.html")

        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            flash("Email address is already registered.")
            return render_template("register.html")

        password_hash = generate_password_hash(password)

        cursor.execute(
            "INSERT INTO users (name, username, email, password_hash) "
            "VALUES (%s, %s, %s, %s)",
            (name, username, email, password_hash)
        )
        user_id = cursor.lastrowid

        cursor.execute(
            "SELECT id FROM levels WHERE level_number = 1"
        )
        level_one = cursor.fetchone()
        if not level_one:
            raise RuntimeError("Level 1 was not found")

        level_one_id = level_one[0]
        cursor.execute(
            "INSERT INTO user_stats "
            "(user_id, current_level, total_xp, player_rank, wins, losses, draws) "
            "VALUES (%s, %s, 0, 'Bronze', 0, 0, 0)",
            (user_id, level_one_id)
        )

        cursor.execute(
            "SELECT id, level_number FROM levels "
            "WHERE level_number BETWEEN 1 AND 30 "
            "ORDER BY level_number"
        )
        levels = cursor.fetchall()
        progress_rows = [
            (user_id, level_id, "Unlocked" if level_number == 1 else "Locked")
            for level_id, level_number in levels
        ]

        cursor.executemany(
            "INSERT INTO user_progress (user_id, level_id, status) "
            "VALUES (%s, %s, %s)",
            progress_rows
        )

        db.commit()
        flash("Registration successful. Please log in.")
        return redirect(url_for("login"))

    except IntegrityError:
        if db:
            db.rollback()
        flash("Username or email address is already registered.")
        return render_template("register.html")

    except Exception:
        if db:
            db.rollback()
        flash("Registration failed. Please try again.")
        return render_template("register.html")

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/db-test")
def db_test():
    try:
        db = get_db()
        db.close()
        return "Database connected successfully!"

    except Exception as e:
        print("Database Error:", e)
        return "Database connection failed!", 500

    
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        flash("Email and password are required.")
        return render_template("login.html")

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "SELECT id, username, password_hash FROM users WHERE email = %s",
            (email,)
        )
        user = cursor.fetchone()

        if not user or not check_password_hash(user[2], password):
            flash("Incorrect email or password.")
            return render_template("login.html")

        session["user_id"] = user[0]
        session["username"] = user[1]
        return redirect(url_for("dashboard"))

    except Exception:
        flash("Unable to log in. Please try again.")
        return render_template("login.html")

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "SELECT u.username, l.level_number, s.total_xp, s.player_rank, "
            "s.wins, s.losses, s.draws "
            "FROM users u "
            "JOIN user_stats s ON s.user_id = u.id "
            "JOIN levels l ON l.id = s.current_level "
            "WHERE u.id = %s",
            (session["user_id"],)
        )
        dashboard_data = cursor.fetchone()

        if not dashboard_data:
            flash("User statistics are unavailable.")
            return render_template(
                "dashboard.html",
                username=session["username"],
                dashboard_data=None
            )

        return render_template(
            "dashboard.html",
            username=dashboard_data[0],
            dashboard_data={
                "current_level": dashboard_data[1],
                "total_xp": dashboard_data[2],
                "player_rank": dashboard_data[3],
                "wins": dashboard_data[4],
                "losses": dashboard_data[5],
                "draws": dashboard_data[6]
            }
        )

    except Exception:
        flash("Unable to load dashboard statistics.")
        return render_template(
            "dashboard.html",
            username=session["username"],
            dashboard_data=None
        )

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/profile")
def profile():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "SELECT u.name, u.username, u.email, u.created_at, "
            "l.level_number, s.player_rank, s.total_xp, "
            "s.wins, s.losses, s.draws "
            "FROM users u "
            "JOIN user_stats s ON s.user_id = u.id "
            "JOIN levels l ON l.id = s.current_level "
            "WHERE u.id = %s",
            (session["user_id"],)
        )
        profile_data = cursor.fetchone()

        if not profile_data:
            flash("Profile or user statistics are unavailable.")
            return render_template("profile.html", profile_data=None)

        return render_template(
            "profile.html",
            profile_data={
                "name": profile_data[0],
                "username": profile_data[1],
                "email": profile_data[2],
                "created_at": profile_data[3],
                "current_level": profile_data[4],
                "player_rank": profile_data[5],
                "total_xp": profile_data[6],
                "wins": profile_data[7],
                "losses": profile_data[8],
                "draws": profile_data[9]
            }
        )

    except Exception:
        flash("Unable to load profile information.")
        return render_template("profile.html", profile_data=None)

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/learning")
def learning():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "SELECT l.id, l.level_number, l.title, l.difficulty "
            "FROM levels l "
            "WHERE EXISTS ("
            "SELECT 1 FROM user_progress p "
            "WHERE p.level_id = l.id AND p.user_id = %s"
            ") "
            "ORDER BY l.level_number ASC",
            (session["user_id"],)
        )
        learning_levels = cursor.fetchall()

        return render_template(
            "learning.html",
            learning_levels=learning_levels
        )

    except Exception:
        flash("Unable to load learning levels.")
        return render_template("learning.html", learning_levels=[])

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/levels")
def levels():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "SELECT l.id, l.level_number, l.title, l.difficulty, l.time_limit, "
            "COALESCE(p.status, 'Locked') "
            "FROM levels l "
            "LEFT JOIN user_progress p "
            "ON p.level_id = l.id AND p.user_id = %s "
            "ORDER BY l.level_number ASC",
            (session["user_id"],)
        )
        levels_data = cursor.fetchall()

        return render_template(
            "levels.html",
            levels_data=levels_data
        )

    except Exception:
        flash("Unable to load levels.")
        return render_template("levels.html", levels_data=[])

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/coding")
def coding():
    if "user_id" not in session:
        return redirect(url_for("login"))

    level_id = request.args.get("level_id", type=int)
    if not level_id:
        flash("Please select a level.")
        return redirect(url_for("levels"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()

        cursor.execute(
            "SELECT status FROM user_progress "
            "WHERE user_id = %s AND level_id = %s",
            (session["user_id"], level_id)
        )
        progress = cursor.fetchone()

        if not progress or progress[0] == "Locked":
            flash("This level is locked.")
            return redirect(url_for("levels"))

        cursor.execute(
            "SELECT id, level_number, title, difficulty "
            "FROM levels WHERE id = %s",
            (level_id,)
        )
        level = cursor.fetchone()

        if not level:
            flash("Level not found.")
            return redirect(url_for("levels"))

        cursor.execute(
            "SELECT title, content, example_code "
            "FROM lessons WHERE level_id = %s",
            (level_id,)
        )
        lessons = cursor.fetchall()

        cursor.execute(
            "SELECT id, title, description, input_format, output_format, "
            "constraints_text, starter_code "
            "FROM problems WHERE level_id = %s",
            (level_id,)
        )
        problems = cursor.fetchall()

        test_cases = []
        for problem in problems:
            cursor.execute(
                "SELECT input_data, expected_output "
                "FROM test_cases "
                "WHERE problem_id = %s AND is_hidden = FALSE",
                (problem[0],)
            )
            test_cases.append(cursor.fetchall())

        return render_template(
            "coding.html",
            level=level,
            lessons=lessons,
            problems=problems,
            test_cases=test_cases
        )

    except Exception:
        flash("Unable to load coding content.")
        return redirect(url_for("levels"))

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/mindgame")
def mindgame():
    return render_template("mindgame.html")


@app.route("/battle")
def battle():
    return render_template("battle.html")


@app.route("/solo_battle")
def solo_battle():
    return render_template("solo_battle.html")


@app.route("/team_battle")
def team_battle():
    return render_template("team_battle.html")


@app.route("/leaderboard")
def leaderboard():
    return render_template("leaderboard.html")


@app.route("/friends")
def friends():
    return render_template("friends.html")


@app.route("/history")
def history():
    return render_template("history.html")


@app.route("/admin")
def admin():
    return render_template("admin.html")


if __name__ == "__main__":
    app.run(debug=True)
