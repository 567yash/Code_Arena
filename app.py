import os
import re
import time
import random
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


def get_challenge_deadline(level_id, time_limit, create_if_missing=True):
    timers = session.setdefault("challenge_deadlines", {})
    key = str(level_id)

    timer = timers.get(key)

    if not timer and create_if_missing:
        timer = {
            "deadline": int(time.time()) + time_limit,
            "remaining_seconds": time_limit,
            "total_seconds": time_limit,
            "paused": False,
            "bonus_seconds": 0
        }
        timers[key] = timer
        session["challenge_deadlines"] = timers
    elif timer and "total_seconds" not in timer:
        timer["total_seconds"] = time_limit
        timers[key] = timer
        session["challenge_deadlines"] = timers
    elif timer and timer.get("paused"):
        timer["deadline"] = int(time.time()) + int(timer.get("remaining_seconds", time_limit))
        timer["paused"] = False
        timers[key] = timer
        session["challenge_deadlines"] = timers
    elif not timer:
        return None

    return int(timer["deadline"])


def challenge_is_expired(level_id):
    timers = session.get("challenge_deadlines", {})
    timer = timers.get(str(level_id))
    if not timer:
        return True
    if timer.get("paused"):
        return True
    return int(time.time()) >= int(timer["deadline"])


def challenge_is_paused(level_id):
    timers = session.get("challenge_deadlines", {})
    timer = timers.get(str(level_id))
    return bool(timer and timer.get("paused"))


def calculate_time_bonus(base_points, level_id):
    timers = session.get("challenge_deadlines", {})
    timer = timers.get(str(level_id))
    if not timer:
        return 0

    if timer.get("paused"):
        return 0

    remaining = max(
        0,
        int(timer["deadline"]) - int(time.time())
    )
    total_seconds = int(timer.get("total_seconds", 0))
    if remaining <= 0 or total_seconds <= 0:
        bonus_percent = 1
    else:
        remaining_percentage = remaining / total_seconds
        bonus_percent = 1 + (9 * remaining_percentage)
        bonus_percent = min(10, max(1, bonus_percent))

    bonus_points = int((base_points * bonus_percent / 100) + 0.5)
    return max(1 if bonus_percent > 1 or remaining <= 0 else 0, bonus_points)


def calculate_rank(total_xp):
    if total_xp >= 3000:
        return "Grandmaster"
    if total_xp >= 2500:
        return "Master"
    if total_xp >= 2000:
        return "Diamond"
    if total_xp >= 1500:
        return "Platinum"
    if total_xp >= 1000:
        return "Gold"
    if total_xp >= 500:
        return "Silver"
    return "Bronze"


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

    if level_id and challenge_is_paused(level_id):
        flash("Challenge is paused. Return to the coding page to resume.")
        return redirect(url_for("coding", level_id=level_id))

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
            "SELECT p.id, p.level_id, p.max_points "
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

        if challenge_is_paused(level_id):
            flash("Challenge is paused. Return to the coding page to resume.")
            return redirect(url_for("coding", level_id=level_id))
        maximum_points = problem[2]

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
        if passed == len(test_cases):
            submission_status = "Accepted"
        else:
            if submission_status == "Accepted":
                submission_status = "Wrong Answer"

        cursor.execute(
            "SELECT COUNT(*) FROM submissions "
            "WHERE user_id = %s AND problem_id = %s "
            "AND status <> 'Pending'",
            (session["user_id"], problem_id)
        )
        attempt_number = cursor.fetchone()[0] + 1
        time_bonus = calculate_time_bonus(maximum_points, level_id) if submission_status == "Accepted" else 0
        awarded_points = (maximum_points + time_bonus) if submission_status == "Accepted" else 0

        xp_awarded = 0
        if submission_status == "Accepted":
            source_reference = "problem_" + str(problem_id)
            cursor.execute(
                "SELECT total_xp FROM user_stats "
                "WHERE user_id = %s FOR UPDATE",
                (session["user_id"],)
            )
            stats_row = cursor.fetchone()
            if not stats_row:
                raise RuntimeError("User statistics record was not found")
            current_total_xp = stats_row[0] or 0

            cursor.execute(
                "SELECT id FROM xp_transactions "
                "WHERE user_id = %s AND source = %s AND source_reference = %s "
                "FOR UPDATE",
                (session["user_id"], "self_learning", source_reference)
            )
            if not cursor.fetchone():
                xp_awarded = awarded_points
                cursor.execute(
                    "INSERT INTO xp_transactions "
                    "(user_id, source, source_reference, xp_amount) "
                    "VALUES (%s, %s, %s, %s)",
                    (
                        session["user_id"],
                        "self_learning",
                        source_reference,
                        xp_awarded
                    )
                )
                cursor.execute(
                    "UPDATE user_stats "
                    "SET total_xp = %s, player_rank = %s "
                    "WHERE user_id = %s",
                    (
                        current_total_xp + xp_awarded,
                        calculate_rank(current_total_xp + xp_awarded),
                        session["user_id"]
                    )
                )
                if cursor.rowcount != 1:
                    raise RuntimeError("User statistics record was not found")

        cursor.execute(
            "INSERT INTO submissions "
            "(user_id, problem_id, match_id, code, language, attempt_number, "
            "status, passed_test_cases, total_test_cases, points) "
            "VALUES (%s, %s, NULL, %s, 'Python', %s, %s, %s, %s, %s)",
            (
                session["user_id"],
                problem_id,
                code,
                attempt_number,
                submission_status,
                passed,
                len(test_cases),
                awarded_points
            )
        )

        if submission_status == "Accepted":
            cursor.execute(
                "SELECT l.id, l.level_number "
                "FROM levels l "
                "WHERE l.id = %s",
                (level_id,)
            )
            current_level = cursor.fetchone()

            if current_level:
                cursor.execute(
                    "SELECT COUNT(*) FROM problems WHERE level_id = %s",
                    (level_id,)
                )
                problem_count = cursor.fetchone()[0]

                if problem_count > 0:
                    cursor.execute(
                        "SELECT COUNT(DISTINCT p.id) "
                        "FROM problems p "
                        "JOIN submissions s "
                        "ON s.problem_id = p.id "
                        "AND s.user_id = %s "
                        "AND s.status = 'Accepted' "
                        "WHERE p.level_id = %s",
                        (session["user_id"], level_id)
                    )
                    solved_problem_count = cursor.fetchone()[0]

                    if solved_problem_count == problem_count:
                        cursor.execute(
                            "UPDATE user_progress "
                            "SET status = 'Completed', "
                            "completed_at = COALESCE(completed_at, NOW()) "
                            "WHERE user_id = %s AND level_id = %s",
                            (session["user_id"], level_id)
                        )

                        cursor.execute(
                            "SELECT id FROM levels "
                            "WHERE level_number = %s",
                            (current_level[1] + 1,)
                        )
                        next_level = cursor.fetchone()

                        if next_level:
                            cursor.execute(
                                "UPDATE user_progress "
                                "SET status = 'Unlocked' "
                                "WHERE user_id = %s AND level_id = %s "
                                "AND status = 'Locked'",
                                (session["user_id"], next_level[0])
                            )

                            cursor.execute(
                                "SELECT current_level FROM user_stats "
                                "WHERE user_id = %s FOR UPDATE",
                                (session["user_id"],)
                            )
                            stats_row = cursor.fetchone()
                            if stats_row and stats_row[0] == level_id:
                                cursor.execute(
                                    "UPDATE user_stats "
                                    "SET current_level = %s "
                                    "WHERE user_id = %s",
                                    (next_level[0], session["user_id"])
                                )

        failed_attempts = 0
        if submission_status != "Accepted":
            cursor.execute(
                "SELECT COUNT(*) FROM submissions "
                "WHERE user_id = %s AND problem_id = %s "
                "AND status IN ('Wrong Answer', 'Syntax Error', 'Runtime Error', "
                "'Time Limit Exceeded', 'Memory Limit Exceeded')",
                (session["user_id"], problem_id)
            )
            failed_attempts = cursor.fetchone()[0]

        assigned_attempt_id = None
        if failed_attempts >= 5:
            cursor.execute(
                "SELECT id FROM mind_game_attempts "
                "WHERE user_id = %s AND problem_id = %s "
                "FOR UPDATE",
                (session["user_id"], problem_id)
            )
            existing_attempt = cursor.fetchone()

            if not existing_attempt:
                cursor.execute(
                    "SELECT m.id "
                    "FROM mind_games m "
                    "JOIN levels l ON l.id = m.level_id "
                    "JOIN problems p ON p.level_id = l.id "
                    "WHERE p.id = %s "
                    "AND m.question NOT LIKE 'Find the missing number:%' "
                    "AND m.question NOT LIKE 'Find the missing number%'",
                    (problem_id,)
                )
                game_rows = cursor.fetchall()

                if game_rows:
                    game_id = random.choice(game_rows)[0]
                    cursor.execute(
                        "INSERT INTO mind_game_attempts "
                        "(user_id, game_id, match_id, problem_id, "
                        "selected_option_id, time_taken, is_correct) "
                        "VALUES (%s, %s, NULL, %s, NULL, NULL, 0)",
                        (session["user_id"], game_id, problem_id)
                    )
                    assigned_attempt_id = cursor.lastrowid

                    timers = session.setdefault("challenge_deadlines", {})
                    timer = timers.get(str(level_id))
                    if timer and not timer.get("paused"):
                        deadline = int(timer["deadline"])
                        remaining = max(0, deadline - int(time.time()))
                        timer["remaining_seconds"] = remaining
                        timer["paused"] = True
                        timers[str(level_id)] = timer
                        session["challenge_deadlines"] = timers

        db.commit()

        if assigned_attempt_id:
            session["active_mind_game_attempt_id"] = assigned_attempt_id
            session["mind_game_problem_id"] = problem_id
            session["mind_game_level_id"] = level_id
            session["brain_game_trigger_pending"] = True
            redirect_target = "mindgame"
        else:
            redirect_target = "coding"

        session["submission_result"] = {
            "status": submission_status,
            "passed": passed,
            "total": len(test_cases),
            "attempt": attempt_number,
            "points": awarded_points,
            "base_points": maximum_points,
            "time_bonus": time_bonus,
            "xp": xp_awarded,
            "failed_attempts": failed_attempts
        }
        if redirect_target == "mindgame":
            return redirect(url_for("mindgame"))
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
            "SELECT id, level_number, title, difficulty, COALESCE(time_limit, 300) "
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

        deadline = get_challenge_deadline(level_id, int(level[4]))
        challenge_expired = int(time.time()) >= deadline if deadline else True

        return render_template(
            "coding.html",
            level=level,
            lessons=lessons,
            problems=problems,
            test_cases=test_cases,
            challenge_deadline=deadline,
            challenge_expired=challenge_expired
        )

    except Exception:
        flash("Unable to load coding content.")
        return redirect(url_for("levels"))

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/restart-challenge", methods=["POST"])
def restart_challenge():
    if "user_id" not in session:
        return redirect(url_for("login"))

    level_id = request.form.get("level_id", type=int)
    if not level_id:
        flash("Please select a challenge.")
        return redirect(url_for("levels"))

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT COALESCE(time_limit, 300) FROM levels WHERE id = %s",
            (level_id,)
        )
        level = cursor.fetchone()
        if not level:
            flash("Level not found.")
            return redirect(url_for("levels"))

        timers = session.setdefault("challenge_deadlines", {})
        timer = timers.get(str(level_id), {})
        bonus_seconds = int(timer.get("bonus_seconds", 0))
        timers[str(level_id)] = {
            "deadline": int(time.time()) + int(level[0]) + bonus_seconds,
            "remaining_seconds": int(level[0]) + bonus_seconds,
            "total_seconds": int(level[0]) + bonus_seconds,
            "paused": False,
            "bonus_seconds": bonus_seconds
        }
        session["challenge_deadlines"] = timers
        flash("Challenge restarted.")
        return redirect(url_for("coding", level_id=level_id))
    finally:
        cursor.close()
        db.close()


@app.route("/pause-challenge", methods=["POST"])
def pause_challenge():
    if "user_id" not in session:
        return "", 401

    level_id = request.form.get("level_id", type=int)
    if not level_id:
        return "", 400

    submitted_remaining = request.form.get("remaining_seconds", type=int)
    timers = session.setdefault("challenge_deadlines", {})
    key = str(level_id)
    timer = timers.get(key)
    if not timer:
        return "", 200

    if timer.get("paused"):
        return "", 200

    deadline = int(timer["deadline"])
    remaining = (
        max(0, submitted_remaining)
        if submitted_remaining is not None
        else max(0, deadline - int(time.time()))
    )
    timer["remaining_seconds"] = remaining
    timer["paused"] = remaining > 0
    timers[key] = timer
    session["challenge_deadlines"] = timers
    return "", 200


@app.route("/mindgame", methods=["GET", "POST"])
def mindgame():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()

        attempt_id = session.get("active_mind_game_attempt_id")
        if request.method == "POST":
            attempt_id = request.form.get("attempt_id", type=int) or attempt_id

        if attempt_id:
            cursor.execute(
                "SELECT a.id, a.game_id, a.problem_id, a.selected_option_id, "
                "m.question, p.level_id "
                "FROM mind_game_attempts a "
                "JOIN mind_games m ON m.id = a.game_id "
                "JOIN problems p ON p.id = a.problem_id "
                "WHERE a.id = %s AND a.user_id = %s",
                (attempt_id, session["user_id"])
            )
            assignment = cursor.fetchone()
        else:
            assignment = None

        if not assignment:
            cursor.execute(
                "SELECT a.id, a.game_id, a.problem_id, a.selected_option_id, "
                "m.question, p.level_id "
                "FROM mind_game_attempts a "
                "JOIN mind_games m ON m.id = a.game_id "
                "JOIN problems p ON p.id = a.problem_id "
                "WHERE a.user_id = %s AND a.selected_option_id IS NULL "
                "ORDER BY a.attempted_at DESC LIMIT 1",
                (session["user_id"],)
            )
            assignment = cursor.fetchone()

        if not assignment:
            level_id = session.get("mind_game_level_id")
            if level_id:
                return redirect(url_for("coding", level_id=level_id))
            return redirect(url_for("levels"))

        if request.method == "POST":
            if assignment[3] is not None:
                flash("This challenge has already been answered.")
                return redirect(url_for("coding", level_id=assignment[5]))

            selected_option_id = request.form.get("option_id", type=int)
            if not selected_option_id:
                flash("Please select an answer.")
                return render_template(
                    "mindgame.html",
                    assignment=assignment,
                    options=[]
                )

            cursor.execute(
                "SELECT is_correct FROM mind_game_options "
                "WHERE id = %s AND game_id = %s",
                (selected_option_id, assignment[1])
            )
            option = cursor.fetchone()

            if not option:
                flash("Invalid answer option.")
                return redirect(url_for("mindgame"))

            cursor.execute(
                "UPDATE mind_game_attempts "
                "SET selected_option_id = %s, is_correct = %s "
                "WHERE id = %s AND user_id = %s "
                "AND selected_option_id IS NULL",
                (selected_option_id, 1 if option[0] else 0,
                 assignment[0], session["user_id"])
            )

            if cursor.rowcount != 1:
                flash("This challenge has already been answered.")
            else:
                if option[0]:
                    for reward_type, reward_value in (
                        ("Bonus Time", 10),
                        ("Brain Game Bonus Points", 10),
                    ):
                        cursor.execute(
                            "SELECT id FROM rewards "
                            "WHERE mind_game_attempt_id = %s "
                            "AND reward_type = %s "
                            "FOR UPDATE",
                            (assignment[0], reward_type)
                        )
                        if not cursor.fetchone():
                            cursor.execute(
                                "INSERT INTO rewards "
                                "(user_id, mind_game_attempt_id, reward_type, "
                                "reward_value, status) "
                                "VALUES (%s, %s, %s, %s, 'Available')",
                                (
                                    session["user_id"],
                                    assignment[0],
                                    reward_type,
                                    reward_value
                                )
                            )

                    timers = session.setdefault("challenge_deadlines", {})
                    timer = timers.get(str(assignment[5]))
                    if timer:
                        bonus_seconds = int(timer.get("bonus_seconds", 0)) + 10
                        remaining = int(timer.get("remaining_seconds", 0)) + 10
                        total_seconds = int(timer.get("total_seconds", 0)) + 10
                        timer["bonus_seconds"] = bonus_seconds
                        timer["remaining_seconds"] = remaining
                        timer["total_seconds"] = total_seconds
                        timer["paused"] = True
                        timers[str(assignment[5])] = timer
                        session["challenge_deadlines"] = timers

                db.commit()
                if option[0]:
                    flash("Correct answer.")
                else:
                    flash("Incorrect answer.")

            session.pop("active_mind_game_attempt_id", None)
            session.pop("brain_game_trigger_pending", None)

            timers = session.setdefault("challenge_deadlines", {})
            timer = timers.get(str(assignment[5]))
            if timer and timer.get("paused"):
                timer["deadline"] = int(time.time()) + int(
                    timer.get("remaining_seconds", 0)
                )
                timer["paused"] = False
                timers[str(assignment[5])] = timer
                session["challenge_deadlines"] = timers

            return redirect(url_for("coding", level_id=assignment[5]))

        cursor.execute(
            "SELECT id, option_text "
            "FROM mind_game_options "
            "WHERE game_id = %s "
            "ORDER BY id",
            (assignment[1],)
        )
        options = cursor.fetchall()

        timers = session.setdefault("challenge_deadlines", {})
        timer = timers.get(str(assignment[5]))
        if timer and not timer.get("paused"):
            deadline = int(timer["deadline"])
            remaining = max(0, deadline - int(time.time()))
            timer["remaining_seconds"] = remaining
            timer["paused"] = True
            timers[str(assignment[5])] = timer
            session["challenge_deadlines"] = timers

        return render_template(
            "mindgame.html",
            assignment=assignment,
            options=options
        )

    except Exception:
        if db:
            db.rollback()
        flash("Unable to load or save the challenge.")
        return redirect(url_for("levels"))
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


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
