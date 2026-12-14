import os
import re
import time
import random
import secrets
import string
import threading
from pathlib import Path

from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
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


@app.before_request
def sweep_expired_battles():
    if "user_id" not in session:
        return None
    if request.endpoint in ("static",):
        return None

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT m.id "
            "FROM matches m "
            "JOIN problems p ON p.id = m.problem_id "
            "JOIN levels l ON l.id = p.level_id "
            "JOIN match_players mp ON mp.match_id = m.id "
            "WHERE m.status = 'Active' "
            "AND m.match_type = '1v1' "
            "AND m.start_time IS NOT NULL "
            "AND UNIX_TIMESTAMP(NOW()) >= "
            "UNIX_TIMESTAMP(m.start_time) + COALESCE(l.time_limit, 300) "
            "GROUP BY m.id"
        )
        expired_match_ids = [row[0] for row in cursor.fetchall()]
    except Exception:
        expired_match_ids = []
    finally:
        cursor.close()
        db.close()


_battle_deadline_worker_lock = threading.Lock()
_battle_deadline_worker_started = False


def recover_abandoned_pending_submissions():
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "UPDATE submissions s "
            "JOIN matches m ON m.id = s.match_id "
            "JOIN problems p ON p.id = m.problem_id "
            "JOIN levels l ON l.id = p.level_id "
            "SET s.status = 'Time Limit Exceeded' "
            "WHERE s.status = 'Pending' "
            "AND m.match_type = '1v1' "
            "AND m.status = 'Active' "
            "AND UNIX_TIMESTAMP(s.submitted_at) <= "
            "UNIX_TIMESTAMP(m.start_time) + COALESCE(l.time_limit, 300) "
            "AND UNIX_TIMESTAMP(NOW()) >= "
            "UNIX_TIMESTAMP(m.start_time) + COALESCE(l.time_limit, 300) + 60"
        )
        db.commit()
        return cursor.rowcount
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()


def sweep_expired_1v1_matches():
    recover_abandoned_pending_submissions()

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT m.id "
            "FROM matches m "
            "JOIN problems p ON p.id = m.problem_id "
            "JOIN levels l ON l.id = p.level_id "
            "WHERE m.match_type = '1v1' "
            "AND m.status = 'Active' "
            "AND m.start_time IS NOT NULL "
            "AND UNIX_TIMESTAMP(NOW()) >= "
            "UNIX_TIMESTAMP(m.start_time) + COALESCE(l.time_limit, 300)"
        )
        expired_match_ids = [row[0] for row in cursor.fetchall()]
    except Exception:
        raise
    finally:
        cursor.close()
        db.close()

    for match_id in expired_match_ids:
        try:
            finalize_battle(match_id)
        except Exception:
            app.logger.exception(
                "Unable to finalize expired 1v1 battle %s",
                match_id
            )


def battle_deadline_worker():
    with app.app_context():
        while True:
            try:
                sweep_expired_1v1_matches()
            except Exception:
                app.logger.exception(
                    "Expired 1v1 battle deadline sweep failed"
                )
            time.sleep(5)


def start_battle_deadline_worker(debug_mode=False):
    global _battle_deadline_worker_started

    if debug_mode and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return

    with _battle_deadline_worker_lock:
        if _battle_deadline_worker_started:
            return
        _battle_deadline_worker_started = True

    worker = threading.Thread(
        target=battle_deadline_worker,
        name="codearena-battle-deadline-worker",
        daemon=True
    )
    worker.start()

    with app.app_context():
        try:
            sweep_expired_1v1_matches()
        except Exception:
            app.logger.exception(
                "Immediate expired 1v1 battle sweep failed"
            )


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


def get_battle_timer(match_id, user_id):
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT m.id, m.status, m.start_time, "
            "COALESCE(l.time_limit, 300) "
            "FROM matches m "
            "JOIN problems p ON p.id = m.problem_id "
            "JOIN levels l ON l.id = p.level_id "
            "JOIN match_players mp "
            "ON mp.match_id = m.id AND mp.user_id = %s "
            "WHERE m.id = %s",
            (user_id, match_id)
        )
        match = cursor.fetchone()
        if not match or match[1] != "Active" or not match[2]:
            return None

        cursor.execute(
            "SELECT UNIX_TIMESTAMP(NOW()), "
            "UNIX_TIMESTAMP(%s), COALESCE(%s, 300)",
            (match[2], match[3])
        )
        server_epoch, start_epoch, time_limit = cursor.fetchone()
        deadline_epoch = int(start_epoch) + int(time_limit)
        remaining = max(0, deadline_epoch - int(server_epoch))
        return {
            "match_id": match[0],
            "deadline_epoch": deadline_epoch,
            "server_epoch": int(server_epoch),
            "remaining_seconds": remaining,
            "time_limit": int(time_limit),
            "expired": remaining <= 0
        }
    finally:
        cursor.close()
        db.close()


def get_battle_result(match_id):
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT m.winner_side, m.status, m.end_time, "
            "mp.side, mp.user_id, u.username, mp.score, "
            "mp.attempts, mp.completion_time, mp.result, "
            "COALESCE(( "
            "SELECT xt.xp_amount "
            "FROM xp_transactions xt "
            "WHERE xt.user_id = mp.user_id "
            "AND xt.source = 'battle' "
            "AND xt.source_reference = CONCAT('match_', m.id) "
            "), 0), s.wins, s.losses, s.draws, s.player_rank "
            "FROM matches m "
            "JOIN match_players mp ON mp.match_id = m.id "
            "JOIN users u ON u.id = mp.user_id "
            "JOIN user_stats s ON s.user_id = mp.user_id "
            "WHERE m.id = %s "
            "ORDER BY mp.side ASC",
            (match_id,)
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        db.close()


def finalize_battle(match_id):
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT m.id, m.status, m.start_time, "
            "COALESCE(l.time_limit, 300), p.id "
            "FROM matches m "
            "JOIN problems p ON p.id = m.problem_id "
            "JOIN levels l ON l.id = p.level_id "
            "WHERE m.id = %s "
            "AND m.match_type = '1v1' "
            "FOR UPDATE",
            (match_id,)
        )
        match = cursor.fetchone()
        if not match or match[1] != "Active":
            db.rollback()
            return False

        cursor.execute(
            "SELECT UNIX_TIMESTAMP(NOW()), "
            "UNIX_TIMESTAMP(%s), COALESCE(%s, 300)",
            (match[2], match[3])
        )
        server_epoch, start_epoch, time_limit = cursor.fetchone()
        deadline_epoch = int(start_epoch) + int(time_limit)
        expired = int(server_epoch) >= deadline_epoch

        cursor.execute(
            "SELECT COUNT(*) "
            "FROM submissions "
            "WHERE match_id = %s "
            "AND status = 'Pending' "
            "AND UNIX_TIMESTAMP(submitted_at) <= %s",
            (match_id, deadline_epoch)
        )
        pending_count = cursor.fetchone()[0]
        if expired and pending_count > 0:
            db.rollback()
            return False

        cursor.execute(
            "SELECT mp.side, mp.user_id, mp.score, mp.completion_time "
            "FROM match_players mp "
            "WHERE mp.match_id = %s "
            "ORDER BY mp.side ASC "
            "FOR UPDATE",
            (match_id,)
        )
        players = cursor.fetchall()
        if len(players) != 2:
            db.rollback()
            return False

        solved = {}
        for side, user_id, score, completion_time in players:
            cursor.execute(
                "SELECT COUNT(*) "
                "FROM submissions "
                "WHERE match_id = %s "
                "AND user_id = %s "
                "AND problem_id = %s "
                "AND status = 'Accepted'",
                (match_id, user_id, match[4])
            )
            solved[side] = cursor.fetchone()[0] > 0

        both_solved = solved.get("A", False) and solved.get("B", False)
        if not expired and not both_solved:
            db.rollback()
            return False

        if solved.get("A") and not solved.get("B"):
            winner_side = "A"
        elif solved.get("B") and not solved.get("A"):
            winner_side = "B"
        elif solved.get("A") and solved.get("B"):
            player_a = next(player for player in players if player[0] == "A")
            player_b = next(player for player in players if player[0] == "B")
            if player_a[2] > player_b[2]:
                winner_side = "A"
            elif player_b[2] > player_a[2]:
                winner_side = "B"
            else:
                completion_a = player_a[3]
                completion_b = player_b[3]
                if completion_a is not None and completion_b is not None:
                    if completion_a < completion_b:
                        winner_side = "A"
                    elif completion_b < completion_a:
                        winner_side = "B"
                    else:
                        winner_side = "Draw"
                elif completion_a is None and completion_b is None:
                    winner_side = "Draw"
                elif completion_a is None:
                    winner_side = "B"
                else:
                    winner_side = "A"
        else:
            winner_side = "Draw"

        cursor.execute(
            "UPDATE matches "
            "SET winner_side = %s, status = 'Completed', end_time = NOW() "
            "WHERE id = %s AND status = 'Active'",
            (winner_side, match_id)
        )
        if cursor.rowcount != 1:
            db.rollback()
            return False

        for side, user_id, score, completion_time in players:
            if winner_side == "Draw":
                result = "Draw"
            elif winner_side == side:
                result = "Win"
            else:
                result = "Loss"
            cursor.execute(
                "UPDATE match_players "
                "SET result = %s "
                "WHERE match_id = %s AND user_id = %s",
                (result, match_id, user_id)
            )

            if winner_side == "Cancelled":
                earned_xp = 0
            elif result == "Win":
                earned_xp = 50
            elif result == "Loss":
                cursor.execute(
                    "SELECT COUNT(*) "
                    "FROM submissions "
                    "WHERE match_id = %s "
                    "AND user_id = %s "
                    "AND status <> 'Pending'",
                    (match_id, user_id)
                )
                evaluated_attempt_count = cursor.fetchone()[0]
                earned_xp = 10 if evaluated_attempt_count > 0 else 0
            else:
                if solved.get("A", False) and solved.get("B", False):
                    earned_xp = 20
                else:
                    earned_xp = 0

            source_reference = "match_" + str(match_id)
            cursor.execute(
                "SELECT id FROM xp_transactions "
                "WHERE user_id = %s "
                "AND source = %s "
                "AND source_reference = %s "
                "FOR UPDATE",
                (user_id, "battle", source_reference)
            )
            if not cursor.fetchone():
                cursor.execute(
                    "INSERT INTO xp_transactions "
                    "(user_id, source, source_reference, xp_amount) "
                    "VALUES (%s, %s, %s, %s)",
                    (user_id, "battle", source_reference, earned_xp)
                )

                cursor.execute(
                    "SELECT total_xp, wins, losses, draws "
                    "FROM user_stats "
                    "WHERE user_id = %s "
                    "FOR UPDATE",
                    (user_id,)
                )
                stats = cursor.fetchone()
                if not stats:
                    raise RuntimeError("User statistics record was not found")

                wins = int(stats[1] or 0)
                losses = int(stats[2] or 0)
                draws = int(stats[3] or 0)
                if result == "Win":
                    wins += 1
                elif result == "Loss":
                    losses += 1
                elif result == "Draw":
                    draws += 1

                new_total_xp = int(stats[0] or 0) + earned_xp
                cursor.execute(
                    "UPDATE user_stats "
                    "SET total_xp = %s, player_rank = %s, "
                    "wins = %s, losses = %s, draws = %s "
                    "WHERE user_id = %s",
                    (
                        new_total_xp,
                        calculate_rank(new_total_xp),
                        wins,
                        losses,
                        draws,
                        user_id
                    )
                )

        db.commit()
        return True
    except Exception:
        db.rollback()
        return False
    finally:
        cursor.close()
        db.close()


@app.route("/battle-status")
def battle_status():
    if "user_id" not in session:
        return jsonify({"error": "Authentication required"}), 401

    match_id = request.args.get("match_id", type=int)
    if not match_id:
        return jsonify({"error": "Match not found"}), 400

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT m.status "
            "FROM matches m "
            "JOIN match_players mp "
            "ON mp.match_id = m.id AND mp.user_id = %s "
            "WHERE m.id = %s",
            (session["user_id"], match_id)
        )
        membership = cursor.fetchone()
        if not membership:
            return jsonify({"error": "Unauthorized or inactive match"}), 403
    finally:
        cursor.close()
        db.close()

    finalize_battle(match_id)
    timer = get_battle_timer(match_id, session["user_id"])
    if timer:
        timer["status"] = "Active"
        return jsonify(timer)

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT status, winner_side "
            "FROM matches WHERE id = %s",
            (match_id,)
        )
        completed = cursor.fetchone()
        if completed and completed[0] == "Completed":
            return jsonify({
                "status": "Completed",
                "winner_side": completed[1],
                "remaining_seconds": 0,
                "expired": True
            })
    finally:
        cursor.close()
        db.close()

    return jsonify({"error": "Inactive match"}), 403


@app.route("/battle-submit", methods=["POST"])
def battle_submit():
    if "user_id" not in session:
        return jsonify({"error": "Authentication required"}), 401

    match_id = request.form.get("match_id", type=int)
    code = request.form.get("code", "")
    if not match_id:
        return jsonify({"error": "Match not found"}), 400
    if not code:
        return jsonify({"error": "Please enter Python code."}), 400

    db = None
    cursor = None
    try:
        db = get_db()
        cursor = db.cursor()
        current_user_id = session["user_id"]
        cursor.execute("SELECT UNIX_TIMESTAMP(NOW())")
        receipt_epoch = int(cursor.fetchone()[0])

        cursor.execute(
            "SELECT m.id, m.status, m.problem_id, m.start_time, "
            "COALESCE(l.time_limit, 300), "
            "UNIX_TIMESTAMP(m.start_time), "
            "mp.user_id, mp.attempts, mp.completion_time "
            "FROM matches m "
            "JOIN problems p ON p.id = m.problem_id "
            "JOIN levels l ON l.id = p.level_id "
            "JOIN match_players mp "
            "ON mp.match_id = m.id AND mp.user_id = %s "
            "WHERE m.id = %s "
            "FOR UPDATE",
            (current_user_id, match_id)
        )
        battle = cursor.fetchone()
        if not battle:
            return jsonify({"error": "Unauthorized or inactive match"}), 403
        if battle[1] != "Active":
            return jsonify({"error": "Battle is not active"}), 409

        deadline_epoch = int(battle[5]) + int(battle[4])
        if receipt_epoch >= deadline_epoch:
            return jsonify({"error": "Time up"}), 410

        if battle[8] is not None:
            return jsonify({"error": "This player already accepted the solution"}), 409

        problem_id = battle[2]
        cursor.execute(
            "SELECT max_points, free_attempts, penalty_points "
            "FROM problems WHERE id = %s",
            (problem_id,)
        )
        scoring = cursor.fetchone()
        if not scoring:
            return jsonify({"error": "Battle problem not found"}), 404

        cursor.execute(
            "SELECT id, input_data, expected_output "
            "FROM test_cases WHERE problem_id = %s "
            "ORDER BY id",
            (problem_id,)
        )
        test_cases = cursor.fetchall()
        if not test_cases:
            return jsonify({"error": "No test cases are available"}), 409

        attempt_number = int(battle[7] or 0) + 1
        cursor.execute(
            "INSERT INTO submissions "
            "(user_id, problem_id, match_id, code, language, attempt_number, "
            "status, passed_test_cases, total_test_cases, points, submitted_at) "
            "VALUES (%s, %s, %s, %s, 'Python', %s, 'Pending', 0, %s, 0, "
            "FROM_UNIXTIME(%s))",
            (
                current_user_id,
                problem_id,
                match_id,
                code,
                attempt_number,
                len(test_cases),
                receipt_epoch
            )
        )
        pending_submission_id = cursor.lastrowid
        passed = 0
        submission_status = "Accepted"
        api_error = None

        for test_case_id, input_data, expected_output in test_cases:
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
            cursor.execute(
                "DELETE FROM submissions "
                "WHERE id = %s AND status = 'Pending'",
                (pending_submission_id,)
            )
            db.commit()
            return jsonify({"error": api_error}), 502

        if passed == len(test_cases):
            submission_status = "Accepted"
        elif submission_status == "Accepted":
            submission_status = "Wrong Answer"

        max_points = int(scoring[0] or 0)
        free_attempts = int(scoring[1] or 0)
        penalty_points = int(scoring[2] or 0)
        earned_points = 0
        if submission_status == "Accepted":
            if attempt_number <= free_attempts:
                earned_points = max_points
            else:
                earned_points = max(
                    0,
                    max_points - penalty_points * (attempt_number - free_attempts)
                )

        cursor.execute(
            "UPDATE submissions "
            "SET status = %s, passed_test_cases = %s, "
            "total_test_cases = %s, points = %s "
            "WHERE id = %s AND status = 'Pending'",
            (
                submission_status,
                passed,
                len(test_cases),
                earned_points,
                pending_submission_id
            )
        )

        cursor.execute(
            "UPDATE match_players "
            "SET attempts = attempts + 1 "
            "WHERE match_id = %s AND user_id = %s "
            "AND completion_time IS NULL",
            (match_id, current_user_id)
        )

        if submission_status == "Accepted":
            completion_time = max(0, receipt_epoch - int(battle[5]))
            cursor.execute(
                "UPDATE match_players "
                "SET score = %s, completion_time = %s "
                "WHERE match_id = %s AND user_id = %s "
                "AND completion_time IS NULL",
                (earned_points, completion_time, match_id, current_user_id)
            )
            cursor.execute(
                "SELECT score, attempts, completion_time "
                "FROM match_players "
                "WHERE match_id = %s AND user_id = %s",
                (match_id, current_user_id)
            )
            player_state = cursor.fetchone()
        else:
            cursor.execute(
                "SELECT score, attempts, completion_time "
                "FROM match_players "
                "WHERE match_id = %s AND user_id = %s",
                (match_id, current_user_id)
            )
            player_state = cursor.fetchone()

        db.commit()
        finalize_battle(match_id)
        return jsonify({
            "status": submission_status,
            "passed": passed,
            "total": len(test_cases),
            "attempt": attempt_number,
            "points": earned_points,
            "score": player_state[0],
            "completion_time": player_state[2],
            "remaining_seconds": max(0, deadline_epoch - receipt_epoch)
        })

    except IntegrityError:
        if db:
            db.rollback()
        return jsonify({"error": "Unable to save battle submission"}), 409
    except Exception:
        if db:
            db.rollback()
        return jsonify({"error": "Unable to submit battle code"}), 500
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/battle-run-code", methods=["POST"])
def battle_run_code():
    if "user_id" not in session:
        return jsonify({"error": "Authentication required"}), 401

    match_id = request.form.get("match_id", type=int)
    code = request.form.get("code", "")
    custom_input = request.form.get("custom_input", "")
    if not match_id:
        return jsonify({"error": "Match not found"}), 400
    if not code:
        return jsonify({"error": "Please enter Python code."}), 400

    timer = get_battle_timer(match_id, session["user_id"])
    if not timer:
        return jsonify({"error": "Unauthorized or inactive match"}), 403
    if timer["expired"]:
        return jsonify({"error": "Time up"}), 410

    result, api_error = execute_judge0(code, custom_input)
    if api_error:
        return jsonify({"error": api_error}), 502

    status = result.get("status") or {}
    return jsonify({
        "output": result.get("stdout") or "",
        "compile_output": result.get("compile_output") or "",
        "stderr": result.get("stderr") or "",
        "status": status.get("description", "Unknown")
    })


@app.route("/solo_battle")
@app.route("/solo_battle", methods=["GET", "POST"])
def solo_battle():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()
        current_user_id = session["user_id"]

        if request.method == "POST":
            action = request.form.get("action", "")

            if action == "__disabled_create_team_room__":
                team_id = request.form.get("team_id", type=int)
                if not team_id:
                    flash("Select a valid team.")
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT id, team_name, created_by "
                    "FROM teams WHERE id = %s FOR UPDATE",
                    (team_id,)
                )
                team = cursor.fetchone()
                if not team:
                    flash("Team not found.")
                    db.rollback()
                    return redirect(url_for("team_battle"))
                if team[2] != current_user_id:
                    flash("Only the team captain can create a battle room.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT tm.user_id "
                    "FROM team_members tm "
                    "WHERE tm.team_id = %s "
                    "ORDER BY tm.user_id "
                    "FOR UPDATE",
                    (team_id,)
                )
                members = [row[0] for row in cursor.fetchall()]
                if len(members) != 2:
                    flash("The team must have exactly two members.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT 1 "
                    "FROM match_players mp "
                    "JOIN matches m ON m.id = mp.match_id "
                    "WHERE mp.team_id = %s "
                    "AND m.status IN ('Waiting', 'Active')",
                    (team_id,)
                )
                if cursor.fetchone():
                    flash("The team is already participating in a battle.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT id FROM problems ORDER BY id ASC LIMIT 1"
                )
                problem = cursor.fetchone()
                if not problem:
                    flash("A coding problem is required before creating a battle room.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                room_code = "".join(
                    secrets.choice(string.ascii_uppercase + string.digits)
                    for _ in range(8)
                )
                cursor.execute(
                    "SELECT id FROM matches "
                    "WHERE room_code = %s FOR UPDATE",
                    (room_code,)
                )
                while cursor.fetchone():
                    room_code = "".join(
                        secrets.choice(string.ascii_uppercase + string.digits)
                        for _ in range(8)
                    )
                    cursor.execute(
                        "SELECT id FROM matches "
                        "WHERE room_code = %s FOR UPDATE",
                        (room_code,)
                    )

                cursor.execute(
                    "INSERT INTO matches "
                    "(room_code, match_type, problem_id, status) "
                    "VALUES (%s, '2v2', %s, 'Waiting')",
                    (room_code, problem[0])
                )
                match_id = cursor.lastrowid

                for member_id in members:
                    cursor.execute(
                        "INSERT INTO match_players "
                        "(match_id, user_id, team_id, side, score, attempts, "
                        "completion_time, bonus_seconds, result) "
                        "VALUES (%s, %s, %s, 'A', 0, 0, NULL, 0, 'Pending')",
                        (match_id, member_id, team_id)
                    )

                db.commit()
                session["team_battle_match_id"] = match_id
                flash("2v2 battle room created.")
                return redirect(url_for(
                    "team_battle",
                    match_room_code=room_code
                ))

            if action == "__disabled_join_team_room__":
                room_code = request.form.get("room_code", "").strip().upper()
                team_id = request.form.get("team_id", type=int)
                if not room_code:
                    flash("Enter a room code.")
                    return redirect(url_for("team_battle"))
                if not team_id:
                    flash("Select a valid team.")
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT id, match_type, status "
                    "FROM matches WHERE room_code = %s FOR UPDATE",
                    (room_code,)
                )
                match = cursor.fetchone()
                if not match:
                    flash("The room code is invalid.")
                    db.rollback()
                    return redirect(url_for("team_battle"))
                if match[1] != "2v2":
                    flash("This is not a 2v2 battle room.")
                    db.rollback()
                    return redirect(url_for("team_battle"))
                if match[2] != "Waiting":
                    flash("This battle room is not available to join.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT id, team_name, created_by "
                    "FROM teams WHERE id = %s FOR UPDATE",
                    (team_id,)
                )
                joining_team = cursor.fetchone()
                if not joining_team:
                    flash("Team not found.")
                    db.rollback()
                    return redirect(url_for("team_battle"))
                if joining_team[2] != current_user_id:
                    flash("Only the team captain can join a battle room.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT tm.user_id "
                    "FROM team_members tm "
                    "WHERE tm.team_id = %s "
                    "ORDER BY tm.user_id "
                    "FOR UPDATE",
                    (team_id,)
                )
                joining_members = [row[0] for row in cursor.fetchall()]
                if len(joining_members) != 2:
                    flash("The team must have exactly two members.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT team_id, user_id, side "
                    "FROM match_players "
                    "WHERE match_id = %s "
                    "ORDER BY side, user_id "
                    "FOR UPDATE",
                    (match[0],)
                )
                existing_players = cursor.fetchall()
                existing_team_ids = {
                    row[0] for row in existing_players if row[0] is not None
                }
                existing_user_ids = {row[1] for row in existing_players}

                if team_id in existing_team_ids:
                    flash("This team has already joined the room.")
                    db.rollback()
                    return redirect(url_for("team_battle"))
                if len(existing_team_ids) == 2 or len(existing_players) >= 4:
                    flash("This battle room is full.")
                    db.rollback()
                    return redirect(url_for("team_battle"))
                if len(existing_team_ids) != 1 or len(existing_players) != 2:
                    flash("This room is not in a valid waiting state.")
                    db.rollback()
                    return redirect(url_for("team_battle"))
                if set(joining_members) & existing_user_ids:
                    flash("Overlapping players cannot join both teams.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                for member_id in joining_members:
                    cursor.execute(
                        "SELECT 1 "
                        "FROM match_players mp "
                        "JOIN matches m ON m.id = mp.match_id "
                        "WHERE mp.user_id = %s "
                        "AND m.status IN ('Waiting', 'Active') "
                        "AND m.id <> %s",
                        (member_id, match[0])
                    )
                    if cursor.fetchone():
                        flash("One or more team members are already in a battle.")
                        db.rollback()
                        return redirect(url_for("team_battle"))

                for member_id in joining_members:
                    cursor.execute(
                        "INSERT INTO match_players "
                        "(match_id, user_id, team_id, side, score, attempts, "
                        "completion_time, bonus_seconds, result) "
                        "VALUES (%s, %s, %s, 'B', 0, 0, NULL, 0, 'Pending')",
                        (match[0], member_id, team_id)
                    )

                db.commit()
                session["team_battle_match_id"] = match[0]
                flash("Joined 2v2 battle room.")
                return redirect(url_for(
                    "team_battle",
                    match_room_code=room_code
                ))

            if action == "create":
                cursor.execute(
                    "SELECT id FROM problems ORDER BY id ASC LIMIT 1"
                )
                problem = cursor.fetchone()
                if not problem:
                    db.rollback()
                    flash("A coding problem is required before creating a battle room.")
                    return redirect(url_for("solo_battle"))

                room_code = "".join(
                    secrets.choice(string.ascii_uppercase + string.digits)
                    for _ in range(8)
                )

                cursor.execute(
                    "SELECT id FROM matches WHERE room_code = %s FOR UPDATE",
                    (room_code,)
                )
                while cursor.fetchone():
                    room_code = "".join(
                        secrets.choice(string.ascii_uppercase + string.digits)
                        for _ in range(8)
                    )
                    cursor.execute(
                        "SELECT id FROM matches WHERE room_code = %s FOR UPDATE",
                        (room_code,)
                    )

                cursor.execute(
                    "INSERT INTO matches "
                    "(room_code, match_type, problem_id, status) "
                    "VALUES (%s, '1v1', %s, 'Waiting')",
                    (room_code, problem[0])
                )
                match_id = cursor.lastrowid

                cursor.execute(
                    "INSERT INTO match_players "
                    "(match_id, user_id, team_id, side, score, attempts, "
                    "completion_time, bonus_seconds, result) "
                    "VALUES (%s, %s, NULL, 'A', 0, 0, NULL, 0, 'Pending')",
                    (match_id, current_user_id)
                )
                db.commit()
                session["solo_battle_match_id"] = match_id
                return redirect(url_for("solo_battle", room_code=room_code))

            if action == "start":
                room_code = request.form.get("room_code", "").strip().upper()
                if not room_code:
                    flash("Enter a room code.")
                    return redirect(url_for("solo_battle"))

                cursor.execute(
                    "SELECT id, room_code, match_type, problem_id, status "
                    "FROM matches WHERE room_code = %s FOR UPDATE",
                    (room_code,)
                )
                match = cursor.fetchone()

                if not match:
                    flash("The room code is invalid.")
                    db.rollback()
                    return redirect(url_for("solo_battle"))
                if match[2] != "1v1":
                    flash("This is not a 1v1 battle room.")
                    db.rollback()
                    return redirect(url_for("solo_battle"))
                if match[4] == "Completed" or match[4] == "Cancelled":
                    flash("This battle room is no longer available.")
                    db.rollback()
                    return redirect(url_for("solo_battle"))

                match_id = match[0]
                cursor.execute(
                    "SELECT mp.side, mp.user_id, u.username "
                    "FROM match_players mp "
                    "JOIN users u ON u.id = mp.user_id "
                    "WHERE mp.match_id = %s "
                    "ORDER BY mp.side ASC FOR UPDATE",
                    (match_id,)
                )
                players = cursor.fetchall()

                if len(players) != 2:
                    flash("Two valid players are required to start.")
                    db.rollback()
                    return redirect(url_for("solo_battle", room_code=room_code))
                if players[0][0] != "A" or players[1][0] != "B":
                    flash("Invalid battle room membership.")
                    db.rollback()
                    return redirect(url_for("solo_battle", room_code=room_code))
                if players[0][1] != current_user_id:
                    flash("Only the room creator can start the battle.")
                    db.rollback()
                    return redirect(url_for("solo_battle", room_code=room_code))

                if match[4] == "Active":
                    db.commit()
                    session["solo_battle_match_id"] = match_id
                    return redirect(url_for("solo_battle", room_code=room_code))

                player_a_id = players[0][1]
                player_b_id = players[1][1]
                cursor.execute(
                    "SELECT s.user_id, l.level_number "
                    "FROM user_stats s "
                    "JOIN levels l ON l.id = s.current_level "
                    "WHERE s.user_id IN (%s, %s)",
                    (player_a_id, player_b_id)
                )
                current_levels = cursor.fetchall()
                if len(current_levels) != 2:
                    flash("Both players must have initialized current-level statistics.")
                    db.rollback()
                    return redirect(url_for("solo_battle", room_code=room_code))

                cursor.execute(
                    "SELECT DISTINCT p.id, p.level_id "
                    "FROM problems p "
                    "JOIN test_cases tc ON tc.problem_id = p.id "
                    "JOIN user_progress a "
                    "ON a.level_id = p.level_id "
                    "AND a.user_id = %s "
                    "AND a.status IN ('Unlocked', 'Completed') "
                    "JOIN user_progress b "
                    "ON b.level_id = p.level_id "
                    "AND b.user_id = %s "
                    "AND b.status IN ('Unlocked', 'Completed') "
                    "WHERE EXISTS ("
                    "SELECT 1 FROM test_cases visible "
                    "WHERE visible.problem_id = p.id "
                    "AND visible.is_hidden = FALSE"
                    ") "
                    "ORDER BY p.id",
                    (player_a_id, player_b_id)
                )
                candidates = cursor.fetchall()

                if not candidates:
                    flash("No coding problem is accessible to both players.")
                    db.rollback()
                    return redirect(url_for("solo_battle", room_code=room_code))

                assigned_problem_id = random.choice(candidates)[0]
                cursor.execute(
                    "UPDATE matches "
                    "SET problem_id = %s, status = 'Active', "
                    "start_time = COALESCE(start_time, NOW()) "
                    "WHERE id = %s AND status = 'Waiting'",
                    (assigned_problem_id, match_id)
                )
                if cursor.rowcount != 1:
                    cursor.execute(
                        "SELECT problem_id, status "
                        "FROM matches WHERE id = %s",
                        (match_id,)
                    )
                    existing_match = cursor.fetchone()
                    if not existing_match or existing_match[1] != "Active":
                        db.rollback()
                        flash("The battle could not be started.")
                        return redirect(url_for("solo_battle", room_code=room_code))

                db.commit()
                session["solo_battle_match_id"] = match_id
                return redirect(url_for("solo_battle", room_code=room_code))

            if action == "join":
                room_code = request.form.get("room_code", "").strip().upper()
                if not room_code:
                    flash("Enter a room code.")
                    return redirect(url_for("solo_battle"))

                cursor.execute(
                    "SELECT id, status, match_type, problem_id "
                    "FROM matches WHERE room_code = %s FOR UPDATE",
                    (room_code,)
                )
                match = cursor.fetchone()

                if not match:
                    flash("The room code is invalid.")
                    db.rollback()
                    return redirect(url_for("solo_battle"))
                if match[2] != "1v1":
                    flash("This is not a 1v1 battle room.")
                    db.rollback()
                    return redirect(url_for("solo_battle"))
                if match[1] != "Waiting":
                    flash("This battle room is not available to join.")
                    db.rollback()
                    return redirect(url_for("solo_battle"))

                match_id = match[0]
                cursor.execute(
                    "SELECT user_id, side FROM match_players "
                    "WHERE match_id = %s "
                    "ORDER BY side ASC FOR UPDATE",
                    (match_id,)
                )
                players = cursor.fetchall()

                if any(user_id == current_user_id for user_id, _ in players):
                    session["solo_battle_match_id"] = match_id
                    db.commit()
                    return redirect(url_for("solo_battle", room_code=room_code))

                if len(players) >= 2:
                    flash("This battle room is full.")
                    db.rollback()
                    return redirect(url_for("solo_battle"))

                if any(side == "B" for _, side in players):
                    flash("This battle room is full.")
                    db.rollback()
                    return redirect(url_for("solo_battle"))

                if any(side == "A" and user_id == current_user_id
                       for user_id, side in players):
                    flash("You cannot join your own room as an opponent.")
                    db.rollback()
                    return redirect(url_for("solo_battle"))

                cursor.execute(
                    "INSERT INTO match_players "
                    "(match_id, user_id, team_id, side, score, attempts, "
                    "completion_time, bonus_seconds, result) "
                    "VALUES (%s, %s, NULL, 'B', 0, 0, NULL, 0, 'Pending')",
                    (match_id, current_user_id)
                )
                db.commit()
                session["solo_battle_match_id"] = match_id
                return redirect(url_for("solo_battle", room_code=room_code))

            flash("Unknown battle room action.")
            db.rollback()
            return redirect(url_for("solo_battle"))

        room_code = request.args.get("room_code", "").strip().upper()
        match_id = session.get("solo_battle_match_id")

        if room_code:
            cursor.execute(
                "SELECT id, room_code, status, match_type "
                "FROM matches WHERE room_code = %s",
                (room_code,)
            )
            match = cursor.fetchone()
        elif match_id:
            cursor.execute(
                "SELECT id, room_code, status, match_type "
                "FROM matches WHERE id = %s",
                (match_id,)
            )
            match = cursor.fetchone()
        else:
            match = None

        room = None
        if match:
            finalize_battle(match[0])
            cursor.execute(
                "SELECT id, room_code, status, match_type "
                "FROM matches WHERE id = %s",
                (match[0],)
            )
            match = cursor.fetchone()

            cursor.execute(
                "SELECT mp.side, mp.user_id, u.username "
                "FROM match_players mp "
                "JOIN users u ON u.id = mp.user_id "
                "WHERE mp.match_id = %s "
                "ORDER BY mp.side ASC",
                (match[0],)
            )
            players = cursor.fetchall()

            if any(player[1] == current_user_id for player in players):
                room = {
                    "match_id": match[0],
                    "room_code": match[1],
                    "status": match[2],
                    "match_type": match[3],
                    "players": players,
                    "availability": (
                        "Ready" if len(players) == 2
                        else "Waiting for opponent"
                    )
                }
                session["solo_battle_match_id"] = match[0]

                if match[2] == "Completed":
                    result_rows = get_battle_result(match[0])
                    room["winner_side"] = result_rows[0][0] if result_rows else None
                    room["result_players"] = result_rows
                    return render_template("solo_battle.html", room=room)

                if match[2] == "Active":
                    cursor.execute(
                        "SELECT p.id, p.title, p.description, p.input_format, "
                        "p.output_format, p.constraints_text, p.starter_code "
                        "FROM matches m "
                        "JOIN problems p ON p.id = m.problem_id "
                        "WHERE m.id = %s",
                        (match[0],)
                    )
                    problem = cursor.fetchone()
                    if not problem:
                        flash("The battle problem is unavailable.")
                        return redirect(url_for("solo_battle"))

                    cursor.execute(
                        "SELECT input_data, expected_output "
                        "FROM test_cases "
                        "WHERE problem_id = %s AND is_hidden = FALSE "
                        "ORDER BY id",
                        (problem[0],)
                    )
                    visible_test_cases = cursor.fetchall()
                    battle_timer = get_battle_timer(match[0], current_user_id)
                    if not battle_timer:
                        flash("The battle timer is unavailable.")
                        return redirect(url_for("solo_battle"))

                    return render_template(
                        "coding.html",
                        battle_mode=True,
                        battle_room={
                            "room_code": match[1],
                            "status": match[2],
                            "players": players
                        },
                        battle_problem=problem,
                        visible_test_cases=visible_test_cases,
                        battle_timer=battle_timer,
                        level=None,
                        lessons=[],
                        problems=[],
                        test_cases=[],
                        challenge_deadline=None,
                        challenge_expired=False
                    )

        return render_template("solo_battle.html", room=room)

    except IntegrityError:
        if db:
            db.rollback()
        flash("The battle room could not be created or joined.")
        return redirect(url_for("solo_battle"))
    except Exception:
        if db:
            db.rollback()
        flash("Unable to load or update the battle room.")
        return redirect(url_for("solo_battle"))
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


def create_team_battle_room(cursor, db, current_user_id):
    team_id = request.form.get("team_id", type=int)
    if not team_id:
        flash("Select a valid team.")
        return redirect(url_for("team_battle"))

    cursor.execute(
        "SELECT id, team_name, created_by "
        "FROM teams WHERE id = %s FOR UPDATE",
        (team_id,)
    )
    team = cursor.fetchone()
    if not team:
        flash("Team not found.")
        db.rollback()
        return redirect(url_for("team_battle"))
    if team[2] != current_user_id:
        flash("Only the team captain can create a battle room.")
        db.rollback()
        return redirect(url_for("team_battle"))

    cursor.execute(
        "SELECT tm.user_id "
        "FROM team_members tm "
        "WHERE tm.team_id = %s "
        "ORDER BY tm.user_id "
        "FOR UPDATE",
        (team_id,)
    )
    members = [row[0] for row in cursor.fetchall()]
    if len(members) != 2:
        flash("The team must have exactly two members.")
        db.rollback()
        return redirect(url_for("team_battle"))

    cursor.execute(
        "SELECT 1 FROM match_players mp "
        "JOIN matches m ON m.id = mp.match_id "
        "WHERE mp.team_id = %s "
        "AND m.status IN ('Waiting', 'Active')",
        (team_id,)
    )
    if cursor.fetchone():
        flash("The team is already participating in a battle.")
        db.rollback()
        return redirect(url_for("team_battle"))

    cursor.execute("SELECT id FROM problems ORDER BY id ASC LIMIT 1")
    problem = cursor.fetchone()
    if not problem:
        flash("A coding problem is required before creating a battle room.")
        db.rollback()
        return redirect(url_for("team_battle"))

    room_code = "".join(
        secrets.choice(string.ascii_uppercase + string.digits)
        for _ in range(8)
    )
    cursor.execute(
        "SELECT id FROM matches "
        "WHERE room_code = %s FOR UPDATE",
        (room_code,)
    )
    while cursor.fetchone():
        room_code = "".join(
            secrets.choice(string.ascii_uppercase + string.digits)
            for _ in range(8)
        )
        cursor.execute(
            "SELECT id FROM matches "
            "WHERE room_code = %s FOR UPDATE",
            (room_code,)
        )

    cursor.execute(
        "INSERT INTO matches "
        "(room_code, match_type, problem_id, status) "
        "VALUES (%s, '2v2', %s, 'Waiting')",
        (room_code, problem[0])
    )
    match_id = cursor.lastrowid
    for member_id in members:
        cursor.execute(
            "INSERT INTO match_players "
            "(match_id, user_id, team_id, side, score, attempts, "
            "completion_time, bonus_seconds, result) "
            "VALUES (%s, %s, %s, 'A', 0, 0, NULL, 0, 'Pending')",
            (match_id, member_id, team_id)
        )

    db.commit()
    session["team_battle_match_id"] = match_id
    flash("2v2 battle room created.")
    return redirect(url_for("team_battle", match_room_code=room_code))


def join_team_battle_room(cursor, db, current_user_id):
    room_code = request.form.get("room_code", "").strip().upper()
    team_id = request.form.get("team_id", type=int)
    if not room_code:
        flash("Enter a room code.")
        return redirect(url_for("team_battle"))
    if not team_id:
        flash("Select a valid team.")
        return redirect(url_for("team_battle"))

    cursor.execute(
        "SELECT id, match_type, status "
        "FROM matches WHERE room_code = %s FOR UPDATE",
        (room_code,)
    )
    match = cursor.fetchone()
    if not match:
        flash("The room code is invalid.")
        db.rollback()
        return redirect(url_for("team_battle"))
    if match[1] != "2v2":
        flash("This is not a 2v2 battle room.")
        db.rollback()
        return redirect(url_for("team_battle"))
    if match[2] != "Waiting":
        flash("This battle room is not available to join.")
        db.rollback()
        return redirect(url_for("team_battle"))

    cursor.execute(
        "SELECT id, team_name, created_by "
        "FROM teams WHERE id = %s FOR UPDATE",
        (team_id,)
    )
    team = cursor.fetchone()
    if not team:
        flash("Team not found.")
        db.rollback()
        return redirect(url_for("team_battle"))
    if team[2] != current_user_id:
        flash("Only the team captain can join a battle room.")
        db.rollback()
        return redirect(url_for("team_battle"))

    cursor.execute(
        "SELECT tm.user_id FROM team_members tm "
        "WHERE tm.team_id = %s "
        "ORDER BY tm.user_id "
        "FOR UPDATE",
        (team_id,)
    )
    joining_members = [row[0] for row in cursor.fetchall()]
    if len(joining_members) != 2:
        flash("The team must have exactly two members.")
        db.rollback()
        return redirect(url_for("team_battle"))

    cursor.execute(
        "SELECT team_id, user_id, side "
        "FROM match_players "
        "WHERE match_id = %s "
        "ORDER BY side, user_id "
        "FOR UPDATE",
        (match[0],)
    )
    existing_players = cursor.fetchall()
    existing_team_ids = {
        row[0] for row in existing_players if row[0] is not None
    }
    existing_user_ids = {row[1] for row in existing_players}

    if team_id in existing_team_ids:
        flash("This team has already joined the room.")
        db.rollback()
        return redirect(url_for("team_battle"))
    if len(existing_team_ids) == 2 or len(existing_players) >= 4:
        flash("This battle room is full.")
        db.rollback()
        return redirect(url_for("team_battle"))
    if len(existing_team_ids) != 1 or len(existing_players) != 2:
        flash("This room is not in a valid waiting state.")
        db.rollback()
        return redirect(url_for("team_battle"))
    if set(joining_members) & existing_user_ids:
        flash("Overlapping players cannot join both teams.")
        db.rollback()
        return redirect(url_for("team_battle"))

    for member_id in joining_members:
        cursor.execute(
            "SELECT 1 FROM match_players mp "
            "JOIN matches m ON m.id = mp.match_id "
            "WHERE mp.user_id = %s "
            "AND m.status IN ('Waiting', 'Active') "
            "AND m.id <> %s",
            (member_id, match[0])
        )
        if cursor.fetchone():
            flash("One or more team members are already in a battle.")
            db.rollback()
            return redirect(url_for("team_battle"))

    for member_id in joining_members:
        cursor.execute(
            "INSERT INTO match_players "
            "(match_id, user_id, team_id, side, score, attempts, "
            "completion_time, bonus_seconds, result) "
            "VALUES (%s, %s, %s, 'B', 0, 0, NULL, 0, 'Pending')",
            (match[0], member_id, team_id)
        )

    db.commit()
    session["team_battle_match_id"] = match[0]
    flash("Joined 2v2 battle room.")
    return redirect(url_for("team_battle", match_room_code=room_code))


@app.route("/team_battle")
@app.route("/team_battle", methods=["GET", "POST"])
def team_battle():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()
        current_user_id = session["user_id"]

        if request.method == "POST":
            action = request.form.get("action", "")

            if action == "create_room":
                return create_team_battle_room(
                    cursor, db, current_user_id
                )

            if action == "join_room":
                return join_team_battle_room(
                    cursor, db, current_user_id
                )

            if action == "create":
                team_name = " ".join(
                    request.form.get("team_name", "").split()
                )
                if not team_name:
                    flash("Team name is required.")
                    return redirect(url_for("team_battle"))
                if len(team_name) > 100:
                    flash("Team name must be 100 characters or fewer.")
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "INSERT INTO teams (team_name, created_by) "
                    "VALUES (%s, %s)",
                    (team_name, current_user_id)
                )
                team_id = cursor.lastrowid
                cursor.execute(
                    "INSERT INTO team_members (team_id, user_id) "
                    "VALUES (%s, %s)",
                    (team_id, current_user_id)
                )
                db.commit()
                session["active_team_id"] = team_id
                flash("Team created.")
                return redirect(url_for("team_battle"))

            if action == "join":
                team_id = request.form.get("team_id", type=int)
                if not team_id:
                    flash("Enter a valid team ID.")
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT id, team_name, created_by "
                    "FROM teams WHERE id = %s "
                    "FOR UPDATE",
                    (team_id,)
                )
                team = cursor.fetchone()
                if not team:
                    flash("Team not found.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT COUNT(*) "
                    "FROM team_members "
                    "WHERE team_id = %s",
                    (team_id,)
                )
                member_count = cursor.fetchone()[0]

                cursor.execute(
                    "SELECT 1 FROM team_members "
                    "WHERE team_id = %s AND user_id = %s",
                    (team_id, current_user_id)
                )
                if cursor.fetchone():
                    session["active_team_id"] = team_id
                    db.commit()
                    flash("You are already a member of this team.")
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT 1 "
                    "FROM match_players mp "
                    "JOIN matches m ON m.id = mp.match_id "
                    "WHERE mp.team_id = %s "
                    "AND m.status IN ('Waiting', 'Active')",
                    (team_id,)
                )
                if cursor.fetchone():
                    db.rollback()
                    flash("Membership cannot change while a team battle is waiting or active.")
                    return redirect(url_for("team_battle"))

                if member_count >= 2:
                    db.rollback()
                    flash("This team is full.")
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "INSERT INTO team_members (team_id, user_id) "
                    "VALUES (%s, %s)",
                    (team_id, current_user_id)
                )
                db.commit()
                session["active_team_id"] = team_id
                flash("Joined team.")
                return redirect(url_for("team_battle"))

            if action in ("leave", "remove"):
                team_id = request.form.get("team_id", type=int)
                if not team_id:
                    flash("Team not found.")
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT id, created_by "
                    "FROM teams WHERE id = %s "
                    "FOR UPDATE",
                    (team_id,)
                )
                team = cursor.fetchone()
                if not team:
                    flash("Team not found.")
                    db.rollback()
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "SELECT 1 "
                    "FROM match_players mp "
                    "JOIN matches m ON m.id = mp.match_id "
                    "WHERE mp.team_id = %s "
                    "AND m.status IN ('Waiting', 'Active')",
                    (team_id,)
                )
                if cursor.fetchone():
                    db.rollback()
                    flash("Membership cannot change while a team battle is waiting or active.")
                    return redirect(url_for("team_battle"))

                if action == "leave":
                    if current_user_id == team[1]:
                        db.rollback()
                        flash("The captain cannot leave the team.")
                        return redirect(url_for("team_battle"))

                    cursor.execute(
                        "DELETE FROM team_members "
                        "WHERE team_id = %s AND user_id = %s",
                        (team_id, current_user_id)
                    )
                    if cursor.rowcount != 1:
                        db.rollback()
                        flash("You are not a member of this team.")
                        return redirect(url_for("team_battle"))

                    db.commit()
                    session.pop("active_team_id", None)
                    flash("You left the team.")
                    return redirect(url_for("team_battle"))

                if current_user_id != team[1]:
                    db.rollback()
                    flash("Only the captain can remove a member.")
                    return redirect(url_for("team_battle"))

                member_id = request.form.get("member_id", type=int)
                if not member_id or member_id == current_user_id:
                    db.rollback()
                    flash("A valid other member is required.")
                    return redirect(url_for("team_battle"))

                cursor.execute(
                    "DELETE FROM team_members "
                    "WHERE team_id = %s AND user_id = %s",
                    (team_id, member_id)
                )
                if cursor.rowcount != 1:
                    db.rollback()
                    flash("The selected user is not a team member.")
                    return redirect(url_for("team_battle"))

                db.commit()
                flash("Team member removed.")
                return redirect(url_for("team_battle"))

            flash("Unknown team action.")
            db.rollback()
            return redirect(url_for("team_battle"))

        active_team_id = request.args.get("team_id", type=int)
        if not active_team_id:
            active_team_id = session.get("active_team_id")

        team = None
        if active_team_id:
            cursor.execute(
                "SELECT t.id, t.team_name, t.created_by, u.username "
                "FROM teams t "
                "JOIN users u ON u.id = t.created_by "
                "WHERE t.id = %s",
                (active_team_id,)
            )
            team = cursor.fetchone()

        team_members = []
        if team:
            cursor.execute(
                "SELECT tm.team_id, tm.user_id, u.username "
                "FROM team_members tm "
                "JOIN users u ON u.id = tm.user_id "
                "WHERE tm.team_id = %s "
                "ORDER BY CASE WHEN tm.user_id = %s THEN 0 ELSE 1 END, "
                "u.username ASC",
                (team[0], team[2])
            )
            team_members = cursor.fetchall()

            if not any(member[1] == current_user_id for member in team_members):
                team = None
                team_members = []
                session.pop("active_team_id", None)

        team_status = None
        if team:
            team_status = "Ready" if len(team_members) == 2 else "Waiting"

        team_room = None
        room_code = request.args.get("match_room_code", "").strip().upper()
        team_match_id = session.get("team_battle_match_id")

        if room_code:
            cursor.execute(
                "SELECT id, room_code, match_type, status "
                "FROM matches WHERE room_code = %s",
                (room_code,)
            )
            team_match = cursor.fetchone()
        elif team_match_id:
            cursor.execute(
                "SELECT id, room_code, match_type, status "
                "FROM matches WHERE id = %s",
                (team_match_id,)
            )
            team_match = cursor.fetchone()
        else:
            team_match = None

        if team_match and team_match[2] == "2v2":
            cursor.execute(
                "SELECT mp.side, mp.team_id, tm.team_name, "
                "tm.created_by, captain.username, mp.user_id, u.username "
                "FROM match_players mp "
                "JOIN teams tm ON tm.id = mp.team_id "
                "JOIN users u ON u.id = mp.user_id "
                "JOIN users captain ON captain.id = tm.created_by "
                "WHERE mp.match_id = %s "
                "ORDER BY mp.side ASC, mp.user_id ASC",
                (team_match[0],)
            )
            room_players = cursor.fetchall()

            if any(player[5] == current_user_id for player in room_players):
                team_ids = {player[1] for player in room_players}
                team_rooms = {}
                for player in room_players:
                    team_rooms.setdefault(player[1], {
                        "team_id": player[1],
                        "team_name": player[2],
                        "captain_username": player[4],
                        "players": []
                    })
                    team_rooms[player[1]]["players"].append({
                        "side": player[0],
                        "user_id": player[5],
                        "username": player[6]
                    })

                team_room = {
                    "match_id": team_match[0],
                    "room_code": team_match[1],
                    "status": team_match[3],
                    "availability": (
                        "Room Ready"
                        if len(team_ids) == 2 and len(room_players) == 4
                        else "Waiting for Opponent"
                    ),
                    "teams": list(team_rooms.values())
                }
                session["team_battle_match_id"] = team_match[0]

        return render_template(
            "team_battle.html",
            team=team,
            team_members=team_members,
            team_status=team_status,
            team_room=team_room
        )

    except IntegrityError:
        if db:
            db.rollback()
        flash("The team could not be updated.")
        return redirect(url_for("team_battle"))
    except Exception:
        if db:
            db.rollback()
        flash("Unable to load or update the team.")
        return redirect(url_for("team_battle"))
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/leaderboard")
def leaderboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "SELECT u.id, u.username, l.level_number, s.player_rank, s.total_xp "
            "FROM user_stats s "
            "JOIN users u ON u.id = s.user_id "
            "JOIN levels l ON l.id = s.current_level "
            "ORDER BY s.total_xp DESC, u.username ASC, u.id ASC"
        )
        rows = cursor.fetchall()

        leaderboard_entries = []
        previous_xp = None
        dense_position = 0
        logged_in_position = None

        for user_id, username, current_level, player_rank, total_xp in rows:
            if previous_xp is None or total_xp != previous_xp:
                dense_position += 1
                previous_xp = total_xp

            if user_id == session["user_id"]:
                logged_in_position = dense_position

            leaderboard_entries.append({
                "position": dense_position,
                "username": username,
                "current_level": current_level,
                "player_rank": player_rank,
                "total_xp": total_xp,
                "is_current_user": user_id == session["user_id"]
            })

        return render_template(
            "leaderboard.html",
            leaderboard_entries=leaderboard_entries,
            logged_in_username=session["username"],
            logged_in_position=logged_in_position
        )

    except Exception:
        flash("Unable to load the leaderboard.")
        return render_template(
            "leaderboard.html",
            leaderboard_entries=[],
            logged_in_username=session.get("username"),
            logged_in_position=None
        )

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/friends", methods=["GET", "POST"])
def friends():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None

    try:
        db = get_db()
        cursor = db.cursor()
        current_user_id = session["user_id"]

        if request.method == "POST":
            action = request.form.get("action", "")

            if action == "send":
                target_id = request.form.get("user_id", type=int)
                if not target_id:
                    flash("User not found.")
                    return redirect(url_for("friends"))
                if target_id == current_user_id:
                    flash("You cannot send a friend request to yourself.")
                    return redirect(url_for("friends"))

                cursor.execute(
                    "SELECT id FROM users "
                    "WHERE id IN (%s, %s) "
                    "ORDER BY id FOR UPDATE",
                    (current_user_id, target_id)
                )
                locked_users = cursor.fetchall()
                if len(locked_users) != 2:
                    flash("User not found.")
                    db.rollback()
                    return redirect(url_for("friends"))

                cursor.execute(
                    "SELECT id, status, sender_id, receiver_id "
                    "FROM friends "
                    "WHERE (sender_id = %s AND receiver_id = %s) "
                    "OR (sender_id = %s AND receiver_id = %s) "
                    "LIMIT 1",
                    (current_user_id, target_id, target_id, current_user_id)
                )
                existing = cursor.fetchone()

                if existing:
                    if existing[1] == "Accepted":
                        flash("You are already friends.")
                    elif existing[1] == "Pending":
                        if existing[2] == current_user_id:
                            flash("Friend request already sent.")
                        else:
                            flash("This user has already sent you a pending request.")
                    else:
                        flash("A previous request exists between these users.")
                else:
                    cursor.execute(
                        "INSERT INTO friends (sender_id, receiver_id, status) "
                        "VALUES (%s, %s, 'Pending')",
                        (current_user_id, target_id)
                    )
                    flash("Friend request sent.")

                db.commit()
                return redirect(url_for("friends"))

            if action in ("accept", "reject"):
                request_id = request.form.get("request_id", type=int)
                if not request_id:
                    flash("Friend request not found.")
                    return redirect(url_for("friends"))

                cursor.execute(
                    "SELECT id, sender_id, receiver_id, status "
                    "FROM friends WHERE id = %s FOR UPDATE",
                    (request_id,)
                )
                friendship = cursor.fetchone()

                if not friendship or friendship[2] != current_user_id:
                    flash("You can only manage requests sent to you.")
                    db.rollback()
                    return redirect(url_for("friends"))
                if friendship[3] != "Pending":
                    flash("This friend request is no longer pending.")
                    db.rollback()
                    return redirect(url_for("friends"))

                new_status = "Accepted" if action == "accept" else "Rejected"
                cursor.execute(
                    "UPDATE friends SET status = %s "
                    "WHERE id = %s AND receiver_id = %s AND status = 'Pending'",
                    (new_status, request_id, current_user_id)
                )
                db.commit()
                flash("Friend request accepted." if action == "accept"
                      else "Friend request rejected.")
                return redirect(url_for("friends"))

            if action == "remove":
                friendship_id = request.form.get("friendship_id", type=int)
                if not friendship_id:
                    flash("Friendship not found.")
                    return redirect(url_for("friends"))

                cursor.execute(
                    "SELECT id, sender_id, receiver_id, status "
                    "FROM friends WHERE id = %s FOR UPDATE",
                    (friendship_id,)
                )
                friendship = cursor.fetchone()

                if not friendship:
                    flash("Friendship not found.")
                    db.rollback()
                    return redirect(url_for("friends"))

                if current_user_id not in (friendship[1], friendship[2]):
                    flash("You do not have permission to remove this friendship.")
                    db.rollback()
                    return redirect(url_for("friends"))
                if friendship[3] != "Accepted":
                    flash("Only accepted friendships can be removed.")
                    db.rollback()
                    return redirect(url_for("friends"))

                cursor.execute(
                    "DELETE FROM friends "
                    "WHERE id = %s "
                    "AND status = 'Accepted' "
                    "AND (sender_id = %s OR receiver_id = %s)",
                    (friendship_id, current_user_id, current_user_id)
                )
                db.commit()
                flash("Friend removed.")
                return redirect(url_for("friends"))

            flash("Unknown friendship action.")
            db.rollback()
            return redirect(url_for("friends"))

        search_query = request.args.get("username", "").strip()
        search_results = []

        if search_query:
            cursor.execute(
                "SELECT id, username "
                "FROM users "
                "WHERE id <> %s "
                "AND LOWER(username) LIKE LOWER(%s) "
                "ORDER BY username ASC, id ASC "
                "LIMIT 50",
                (current_user_id, "%" + search_query + "%")
            )
            candidates = cursor.fetchall()

            for candidate_id, username in candidates:
                cursor.execute(
                    "SELECT id, sender_id, receiver_id, status "
                    "FROM friends "
                    "WHERE (sender_id = %s AND receiver_id = %s) "
                    "OR (sender_id = %s AND receiver_id = %s) "
                    "ORDER BY id DESC "
                    "LIMIT 1",
                    (current_user_id, candidate_id,
                     candidate_id, current_user_id)
                )
                friendship = cursor.fetchone()
                status = "None"
                friendship_id = None
                if friendship:
                    friendship_id = friendship[0]
                    if friendship[3] == "Accepted":
                        status = "Friends"
                    elif friendship[3] == "Pending":
                        status = (
                            "Request Sent"
                            if friendship[1] == current_user_id
                            else "Request Received"
                        )
                    else:
                        status = "Rejected"

                search_results.append({
                    "id": candidate_id,
                    "username": username,
                    "status": status,
                    "friendship_id": friendship_id
                })

        cursor.execute(
            "SELECT f.id, u.id, u.username "
            "FROM friends f "
            "JOIN users u ON u.id = f.sender_id "
            "WHERE f.receiver_id = %s AND f.status = 'Pending'",
            (current_user_id,)
        )
        incoming_requests = cursor.fetchall()

        cursor.execute(
            "SELECT f.id, u.id, u.username "
            "FROM friends f "
            "JOIN users u ON u.id = f.receiver_id "
            "WHERE f.sender_id = %s AND f.status = 'Pending'",
            (current_user_id,)
        )
        outgoing_requests = cursor.fetchall()

        cursor.execute(
            "SELECT f.id, u.id, u.username "
            "FROM friends f "
            "JOIN users u "
            "ON u.id = CASE "
            "WHEN f.sender_id = %s THEN f.receiver_id "
            "ELSE f.sender_id END "
            "WHERE f.status = 'Accepted' "
            "AND (f.sender_id = %s OR f.receiver_id = %s) "
            "ORDER BY u.username ASC, u.id ASC",
            (current_user_id, current_user_id, current_user_id)
        )
        friends_list = cursor.fetchall()

        return render_template(
            "friends.html",
            search_query=search_query,
            search_results=search_results,
            incoming_requests=incoming_requests,
            outgoing_requests=outgoing_requests,
            friends_list=friends_list
        )

    except IntegrityError:
        if db:
            db.rollback()
        flash("The friendship could not be updated.")
        return redirect(url_for("friends"))
    except Exception:
        if db:
            db.rollback()
        flash("Unable to load or update friendships.")
        return redirect(url_for("friends"))
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/history")
def history():
    return render_template("history.html")


@app.route("/admin")
def admin():
    return render_template("admin.html")


if __name__ == "__main__":
    start_battle_deadline_worker(debug_mode=True)
    app.run(debug=True)
else:
    start_battle_deadline_worker(debug_mode=False)
