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


@app.context_processor
def achievement_notification_context():
    notifications = session.pop("achievement_notifications", []) if "user_id" in session else []
    return {"achievement_notifications": notifications}


@app.before_request
def sweep_expired_battles():
    if "user_id" not in session:
        return None
    if request.endpoint in ("static",):
        return None

    if "achievement_seen_ids" not in session:
        db = get_db()
        cursor = db.cursor()
        try:
            cursor.execute(
                "SELECT achievement_id "
                "FROM user_achievements "
                "WHERE user_id = %s",
                (session["user_id"],)
            )
            session["achievement_seen_ids"] = [
                int(row[0]) for row in cursor.fetchall()
            ]
        except Exception:
            session["achievement_seen_ids"] = []
        finally:
            cursor.close()
            db.close()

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
        cursor.execute(
            "DELETE s "
            "FROM submissions s "
            "JOIN matches m ON m.id = s.match_id "
            "JOIN problems p ON p.id = m.problem_id "
            "JOIN levels l ON l.id = p.level_id "
            "WHERE s.status = 'Pending' "
            "AND m.match_type = '2v2' "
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
    sweep_expired_waiting_rooms()

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT m.id "
            "FROM matches m "
            "JOIN problems p ON p.id = m.problem_id "
            "JOIN levels l ON l.id = p.level_id "
            "WHERE m.match_type IN ('1v1', '2v2') "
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


def expire_waiting_room_if_needed(cursor, db, match_id):
    cursor.execute(
        "SELECT status, "
        "UNIX_TIMESTAMP(created_at), UNIX_TIMESTAMP(NOW()) "
        "FROM matches "
        "WHERE id = %s "
        "FOR UPDATE",
        (match_id,)
    )
    match = cursor.fetchone()
    if not match or match[0] != "Waiting":
        return False

    created_epoch = int(match[1] or 0)
    server_epoch = int(match[2] or 0)
    if server_epoch - created_epoch < 300:
        return False

    cursor.execute(
        "UPDATE matches "
        "SET status = 'Cancelled' "
        "WHERE id = %s AND status = 'Waiting'",
        (match_id,)
    )
    if cursor.rowcount == 1:
        db.commit()
        return True
    db.rollback()
    return False


def sweep_expired_waiting_rooms():
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT id "
            "FROM matches "
            "WHERE status = 'Waiting' "
            "AND UNIX_TIMESTAMP(created_at) + 300 <= UNIX_TIMESTAMP(NOW()) "
            "FOR UPDATE"
        )
        match_ids = [row[0] for row in cursor.fetchall()]
        if not match_ids:
            db.commit()
            return 0

        cursor.executemany(
            "UPDATE matches "
            "SET status = 'Cancelled' "
            "WHERE id = %s AND status = 'Waiting'",
            [(match_id,) for match_id in match_ids]
        )
        db.commit()
        return cursor.rowcount
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        db.close()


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

        newly_unlocked = check_and_unlock_achievements(
            cursor,
            session["user_id"]
        )
        queue_achievement_notifications(session["user_id"], newly_unlocked)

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
            "INSERT INTO users (name, username, email, password_hash, role) "
            "VALUES (%s, %s, %s, %s, 'user')",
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
    if "user_id" not in session:
        return redirect(url_for("register"))
    return redirect(url_for("dashboard"))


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
            "SELECT u.username, u.role, l.level_number, s.total_xp, s.player_rank, "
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
                dashboard_data=None,
                is_admin=False
            )

        return render_template(
            "dashboard.html",
            username=dashboard_data[0],
            dashboard_data={
                "current_level": dashboard_data[2],
                "total_xp": dashboard_data[3],
                "player_rank": dashboard_data[4],
                "wins": dashboard_data[5],
                "losses": dashboard_data[6],
                "draws": dashboard_data[7]
            },
            is_admin=(dashboard_data[1] == "admin")
        )

    except Exception:
        flash("Unable to load dashboard statistics.")
        return render_template(
            "dashboard.html",
            username=session["username"],
            dashboard_data=None,
            is_admin=False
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


def check_and_unlock_achievements(cursor, user_id):
    cursor.execute(
        "SELECT id, title, description, required_value "
        "FROM achievements "
        "ORDER BY id"
    )
    achievements = cursor.fetchall()

    cursor.execute(
        "SELECT COUNT(DISTINCT problem_id) "
        "FROM submissions "
        "WHERE user_id = %s AND status = 'Accepted'",
        (user_id,)
    )
    solved_problem_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT COUNT(DISTINCT level_id) "
        "FROM user_progress "
        "WHERE user_id = %s AND status = 'Completed'",
        (user_id,)
    )
    completed_level_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT COUNT(*) "
        "FROM match_players mp "
        "JOIN matches m ON m.id = mp.match_id "
        "WHERE mp.user_id = %s "
        "AND mp.result = 'Win' "
        "AND m.status = 'Completed' "
        "AND m.match_type = '1v1'",
        (user_id,)
    )
    battle_victory_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT COUNT(*) "
        "FROM match_players mp "
        "JOIN matches m ON m.id = mp.match_id "
        "WHERE mp.user_id = %s "
        "AND mp.result = 'Win' "
        "AND m.status = 'Completed' "
        "AND m.match_type = '2v2'",
        (user_id,)
    )
    team_victory_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT COUNT(DISTINCT game_id) "
        "FROM mind_game_attempts "
        "WHERE user_id = %s AND is_correct = 1",
        (user_id,)
    )
    completed_mind_game_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT total_xp FROM user_stats WHERE user_id = %s",
        (user_id,)
    )
    xp_row = cursor.fetchone()
    total_xp = int(xp_row[0] or 0) if xp_row else 0

    newly_unlocked = []
    for achievement_id, title, description, required_value in achievements:
        required_value = int(required_value or 0)
        text = ("%s %s" % (title or "", description or "")).lower()

        if "mind" in text or "brain" in text or "game" in text:
            actual_value = completed_mind_game_count
        elif "team" in text and ("win" in text or "victory" in text or "batt" in text):
            actual_value = team_victory_count
        elif "level" in text or "learning" in text:
            actual_value = completed_level_count
        elif "xp" in text or "experience" in text:
            actual_value = total_xp
        elif "solve" in text or "coding problem" in text or "code " in text:
            actual_value = solved_problem_count
        elif "win" in text or "victory" in text or "batt" in text:
            actual_value = battle_victory_count
        else:
            continue

        if actual_value >= required_value:
            cursor.execute(
                "INSERT IGNORE INTO user_achievements "
                "(user_id, achievement_id, earned_at) "
                "VALUES (%s, %s, NOW())",
                (user_id, achievement_id)
            )
            if cursor.rowcount == 1:
                newly_unlocked.append({
                    "id": achievement_id,
                    "title": title,
                    "description": description
                })
    return newly_unlocked


def get_achievement_progress(cursor, user_id):
    cursor.execute(
        "SELECT COUNT(DISTINCT problem_id) "
        "FROM submissions "
        "WHERE user_id = %s AND status = 'Accepted'",
        (user_id,)
    )
    solved_problem_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT COUNT(DISTINCT level_id) "
        "FROM user_progress "
        "WHERE user_id = %s AND status = 'Completed'",
        (user_id,)
    )
    completed_level_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT COUNT(*) "
        "FROM match_players mp JOIN matches m ON m.id = mp.match_id "
        "WHERE mp.user_id = %s AND mp.result = 'Win' "
        "AND m.status = 'Completed' AND m.match_type = '1v1'",
        (user_id,)
    )
    battle_victory_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT COUNT(*) "
        "FROM match_players mp JOIN matches m ON m.id = mp.match_id "
        "WHERE mp.user_id = %s AND mp.result = 'Win' "
        "AND m.status = 'Completed' AND m.match_type = '2v2'",
        (user_id,)
    )
    team_victory_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT COUNT(DISTINCT game_id) "
        "FROM mind_game_attempts "
        "WHERE user_id = %s AND is_correct = 1",
        (user_id,)
    )
    completed_mind_game_count = int(cursor.fetchone()[0] or 0)

    cursor.execute(
        "SELECT total_xp FROM user_stats WHERE user_id = %s",
        (user_id,)
    )
    xp_row = cursor.fetchone()
    total_xp = int(xp_row[0] or 0) if xp_row else 0

    cursor.execute(
        "SELECT a.id, a.title, a.description, a.required_value, ua.earned_at "
        "FROM achievements a "
        "LEFT JOIN user_achievements ua "
        "ON ua.achievement_id = a.id AND ua.user_id = %s "
        "ORDER BY a.id",
        (user_id,)
    )
    progress = []
    for achievement_id, title, description, required_value, earned_at in cursor.fetchall():
        required_value = int(required_value or 0)
        text = ("%s %s" % (title or "", description or "")).lower()

        if "mind" in text or "brain" in text or "game" in text:
            current_value = completed_mind_game_count
        elif "team" in text and ("win" in text or "victory" in text or "batt" in text):
            current_value = team_victory_count
        elif "level" in text or "learning" in text:
            current_value = completed_level_count
        elif "xp" in text or "experience" in text:
            current_value = total_xp
        elif "solve" in text or "coding problem" in text or "code " in text:
            current_value = solved_problem_count
        elif "win" in text or "victory" in text or "batt" in text:
            current_value = battle_victory_count
        else:
            current_value = 0

        if required_value > 0:
            remaining_value = max(0, required_value - max(0, current_value))
            percent = min(100, int((max(0, current_value) * 100.0) / required_value))
        else:
            remaining_value = 0
            percent = 100 if earned_at is not None else 0

        progress.append({
            "id": achievement_id,
            "title": title,
            "description": description,
            "required_value": required_value,
            "current_value": max(0, current_value),
            "remaining_value": remaining_value,
            "percent": percent,
            "earned_at": earned_at,
            "unlocked": earned_at is not None
        })
    return progress


def queue_achievement_notifications(user_id, unlocked):
    if not unlocked:
        return
    seen = set(session.setdefault("achievement_seen_ids", []))
    pending = session.setdefault("achievement_notifications", [])
    for achievement in unlocked:
        achievement_id = int(achievement["id"])
        if achievement_id not in seen:
            pending.append(achievement)
            seen.add(achievement_id)
    session["achievement_seen_ids"] = list(seen)
    session["achievement_notifications"] = pending


def sync_achievement_notifications(cursor, user_id):
    cursor.execute(
        "SELECT a.id, a.title, a.description "
        "FROM achievements a "
        "JOIN user_achievements ua "
        "ON ua.achievement_id = a.id "
        "WHERE ua.user_id = %s "
        "ORDER BY ua.earned_at ASC, a.id ASC",
        (user_id,)
    )
    unlocked_rows = cursor.fetchall()
    seen = set(session.setdefault("achievement_seen_ids", []))
    newly_unlocked = []
    for achievement_id, title, description in unlocked_rows:
        achievement_id = int(achievement_id)
        if achievement_id not in seen:
            achievement = {
                "id": achievement_id,
                "title": title,
                "description": description
            }
            newly_unlocked.append(achievement)
            seen.add(achievement_id)
    session["achievement_seen_ids"] = list(seen)
    return newly_unlocked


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
            return render_template(
                "profile.html",
                profile_data=None,
                achievements=[],
                achievement_summary={"unlocked": 0, "total": 0, "progress": 0}
            )

        newly_unlocked = check_and_unlock_achievements(
            cursor,
            session["user_id"]
        )
        queue_achievement_notifications(session["user_id"], newly_unlocked)
        db.commit()

        achievements = get_achievement_progress(
            cursor,
            session["user_id"]
        )
        unlocked_count = sum(1 for achievement in achievements if achievement["unlocked"])
        achievement_total = len(achievements)
        achievement_progress = (
            round((unlocked_count * 100.0) / achievement_total, 1)
            if achievement_total > 0
            else 0.0
        )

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
            },
            achievements=achievements,
            achievement_summary={
                "unlocked": unlocked_count,
                "total": achievement_total,
                "progress": achievement_progress
            }
        )

    except Exception:
        flash("Unable to load profile information.")
        return render_template(
            "profile.html",
            profile_data=None,
            achievements=[],
            achievement_summary={"unlocked": 0, "total": 0, "progress": 0}
        )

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

                    newly_unlocked = check_and_unlock_achievements(
                        cursor,
                        session["user_id"]
                    )
                    queue_achievement_notifications(
                        session["user_id"],
                        newly_unlocked
                    )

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
    if "user_id" not in session:
        return redirect(url_for("login"))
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


def finalize_team_battle(match_id):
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
            "AND m.match_type = '2v2' "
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
        if pending_count > 0:
            db.rollback()
            return False

        cursor.execute(
            "SELECT mp.side, mp.team_id, mp.user_id, mp.score, "
            "mp.completion_time "
            "FROM match_players mp "
            "WHERE mp.match_id = %s "
            "ORDER BY mp.side ASC, mp.user_id ASC "
            "FOR UPDATE",
            (match_id,)
        )
        players = cursor.fetchall()
        if len(players) != 4:
            db.rollback()
            return False

        side_a = [player for player in players if player[0] == "A"]
        side_b = [player for player in players if player[0] == "B"]
        team_ids = {player[1] for player in players if player[1] is not None}
        if len(side_a) != 2 or len(side_b) != 2 or len(team_ids) != 2:
            db.rollback()
            return False

        solvers = {"A": 0, "B": 0}
        solved_ids = {"A": [], "B": []}
        for side, team_id, user_id, score, completion_time in players:
            cursor.execute(
                "SELECT COUNT(*) "
                "FROM submissions "
                "WHERE match_id = %s "
                "AND user_id = %s "
                "AND problem_id = %s "
                "AND status = 'Accepted'",
                (match_id, user_id, match[4])
            )
            if cursor.fetchone()[0] > 0:
                solvers[side] += 1
                solved_ids[side].append(user_id)

        all_solved = solvers["A"] + solvers["B"] == 4
        if not expired and not all_solved:
            db.rollback()
            return False

        score_a = sum(int(player[3] or 0) for player in side_a)
        score_b = sum(int(player[3] or 0) for player in side_b)

        if solvers["A"] + solvers["B"] == 0:
            winner_side = "Draw"
        elif score_a > score_b:
            winner_side = "A"
        elif score_b > score_a:
            winner_side = "B"
        elif solvers["A"] > solvers["B"]:
            winner_side = "A"
        elif solvers["B"] > solvers["A"]:
            winner_side = "B"
        else:
            completion_a = sum(
                int(player[4] or 0)
                for player in side_a
                if player[2] in solved_ids["A"]
            )
            completion_b = sum(
                int(player[4] or 0)
                for player in side_b
                if player[2] in solved_ids["B"]
            )
            if completion_a < completion_b:
                winner_side = "A"
            elif completion_b < completion_a:
                winner_side = "B"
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

        for side, team_id, user_id, score, completion_time in players:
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

            source_reference = "match_" + str(match_id)
            cursor.execute(
                "SELECT id FROM xp_transactions "
                "WHERE user_id = %s "
                "AND source = %s "
                "AND source_reference = %s "
                "FOR UPDATE",
                (user_id, "battle", source_reference)
            )
            if cursor.fetchone():
                continue

            earned_xp = 0
            if solvers["A"] + solvers["B"] > 0:
                if winner_side == "Draw":
                    cursor.execute(
                        "SELECT COUNT(*) "
                        "FROM submissions "
                        "WHERE match_id = %s "
                        "AND user_id = %s "
                        "AND problem_id = %s "
                        "AND status = 'Accepted'",
                        (match_id, user_id, match[4])
                    )
                    if cursor.fetchone()[0] > 0:
                        earned_xp = 20
                elif result == "Win":
                    cursor.execute(
                        "SELECT COUNT(*) "
                        "FROM submissions "
                        "WHERE match_id = %s "
                        "AND user_id = %s "
                        "AND status <> 'Pending'",
                        (match_id, user_id)
                    )
                    if cursor.fetchone()[0] > 0:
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
                    if cursor.fetchone()[0] > 0:
                        earned_xp = 10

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

        for _, _, team_player_user_id, _, _ in players:
            check_and_unlock_achievements(cursor, team_player_user_id)

        db.commit()
        return True
    except Exception:
        db.rollback()
        return False
    finally:
        cursor.close()
        db.close()


def finalize_battle(match_id):
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT match_type FROM matches WHERE id = %s FOR UPDATE",
            (match_id,)
        )
        match_type_row = cursor.fetchone()
        if match_type_row and match_type_row[0] == "2v2":
            db.commit()
            cursor.close()
            db.close()
            cursor = None
            db = None
            return finalize_team_battle(match_id)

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

        for _, player_user_id, _, _ in players:
            check_and_unlock_achievements(cursor, player_user_id)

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
    achievement_notifications = []
    db = get_db()
    cursor = db.cursor()
    try:
        achievement_notifications = sync_achievement_notifications(
            cursor,
            session["user_id"]
        )
    finally:
        cursor.close()
        db.close()
    timer = get_battle_timer(match_id, session["user_id"])
    if timer:
        timer["status"] = "Active"
        timer["achievement_notifications"] = achievement_notifications
        db = get_db()
        cursor = db.cursor()
        try:
            cursor.execute(
                "SELECT m.match_type "
                "FROM matches m WHERE m.id = %s",
                (match_id,)
            )
            match_type_row = cursor.fetchone()
            if match_type_row and match_type_row[0] == "2v2":
                cursor.execute(
                    "SELECT mp.side, mp.user_id, u.username, mp.score, "
                    "mp.attempts, mp.completion_time "
                    "FROM match_players mp "
                    "JOIN users u ON u.id = mp.user_id "
                    "WHERE mp.match_id = %s "
                    "ORDER BY mp.side ASC, mp.user_id ASC",
                    (match_id,)
                )
                player_scores = cursor.fetchall()
                timer["team_a_score"] = sum(
                    int(row[3] or 0) for row in player_scores
                    if row[0] == "A"
                )
                timer["team_b_score"] = sum(
                    int(row[3] or 0) for row in player_scores
                    if row[0] == "B"
                )
                timer["player_scores"] = [
                    {
                        "side": row[0],
                        "user_id": row[1],
                        "username": row[2],
                        "score": int(row[3] or 0),
                        "attempts": int(row[4] or 0),
                        "completion_time": row[5]
                    }
                    for row in player_scores
                ]
        finally:
            cursor.close()
            db.close()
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
                "expired": True,
                "achievement_notifications": achievement_notifications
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
            "mp.user_id, mp.attempts, mp.completion_time, m.match_type "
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
        if battle[9] not in ("1v1", "2v2"):
            return jsonify({"error": "Invalid match type"}), 409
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
            "WHERE id = %s AND status = 'Pending' "
            "AND EXISTS ("
            "SELECT 1 FROM matches "
            "WHERE id = %s AND status = 'Active'"
            ")",
            (
                submission_status,
                passed,
                len(test_cases),
                earned_points,
                pending_submission_id,
                match_id
            )
        )
        if cursor.rowcount != 1:
            db.rollback()
            return jsonify({"error": "Battle has already completed"}), 409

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
        notification_db = get_db()
        notification_cursor = notification_db.cursor()
        try:
            achievement_notifications = sync_achievement_notifications(
                notification_cursor,
                current_user_id
            )
        finally:
            notification_cursor.close()
            notification_db.close()
        return jsonify({
            "status": submission_status,
            "passed": passed,
            "total": len(test_cases),
            "attempt": attempt_number,
            "points": earned_points,
            "score": player_state[0],
            "completion_time": player_state[2],
            "remaining_seconds": max(0, deadline_epoch - receipt_epoch),
            "achievement_notifications": achievement_notifications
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
                if expire_waiting_room_if_needed(cursor, db, match[0]):
                    flash("Room Expired. No opponent joined your room. Please create a new room to continue.")
                    db.commit()
                    return redirect(url_for("team_battle"))
                if expire_waiting_room_if_needed(cursor, db, match[0]):
                    flash("Room Expired. No opponent joined your room. Please create a new room to continue.")
                    db.commit()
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
                if expire_waiting_room_if_needed(cursor, db, match[0]):
                    flash("Room Expired. No opponent joined your room. Please create a new room to continue.")
                    db.commit()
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
                if expire_waiting_room_if_needed(cursor, db, match[0]):
                    flash("Room Expired. No opponent joined your room. Please create a new room to continue.")
                    db.commit()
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
            expire_waiting_room_if_needed(cursor, db, match[0])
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


def start_team_battle_room(cursor, db, current_user_id):
    room_code = request.form.get("room_code", "").strip().upper()
    if not room_code:
        flash("Enter a room code.")
        return redirect(url_for("team_battle"))

    cursor.execute(
        "SELECT id, room_code, match_type, problem_id, status "
        "FROM matches WHERE room_code = %s FOR UPDATE",
        (room_code,)
    )
    match = cursor.fetchone()
    if not match:
        flash("The room code is invalid.")
        db.rollback()
        return redirect(url_for("team_battle"))
    if expire_waiting_room_if_needed(cursor, db, match[0]):
        flash("Room Expired. No opponent joined your room. Please create a new room to continue.")
        db.commit()
        return redirect(url_for("team_battle"))
    if match[2] != "2v2":
        flash("This is not a 2v2 battle room.")
        db.rollback()
        return redirect(url_for("team_battle"))
    if match[4] == "Completed" or match[4] == "Cancelled":
        flash("This battle room is no longer available.")
        db.rollback()
        return redirect(url_for("team_battle"))

    match_id = match[0]
    cursor.execute(
        "SELECT mp.side, mp.team_id, mp.user_id, tm.created_by "
        "FROM match_players mp "
        "JOIN teams tm ON tm.id = mp.team_id "
        "WHERE mp.match_id = %s "
        "ORDER BY mp.side ASC, mp.user_id ASC "
        "FOR UPDATE",
        (match_id,)
    )
    players = cursor.fetchall()
    if len(players) != 4:
        flash("Two teams with two players each are required to start.")
        db.rollback()
        return redirect(url_for("team_battle", match_room_code=room_code))

    side_a = [player for player in players if player[0] == "A"]
    side_b = [player for player in players if player[0] == "B"]
    if len(side_a) != 2 or len(side_b) != 2:
        flash("The 2v2 room has invalid team membership.")
        db.rollback()
        return redirect(url_for("team_battle", match_room_code=room_code))

    team_ids = {player[1] for player in players}
    if len(team_ids) != 2:
        flash("Two distinct teams are required to start.")
        db.rollback()
        return redirect(url_for("team_battle", match_room_code=room_code))

    if side_a[0][3] != current_user_id:
        flash("Only the Side A team captain can start the battle.")
        db.rollback()
        return redirect(url_for("team_battle", match_room_code=room_code))

    if match[4] == "Active":
        db.commit()
        session["team_battle_match_id"] = match_id
        return redirect(url_for("team_battle", match_room_code=room_code))

    player_ids = [player[2] for player in players]
    cursor.execute(
        "SELECT DISTINCT p.id, p.level_id "
        "FROM problems p "
        "JOIN test_cases tc ON tc.problem_id = p.id "
        "WHERE EXISTS ("
        "SELECT 1 FROM test_cases visible "
        "WHERE visible.problem_id = p.id "
        "AND visible.is_hidden = FALSE"
        ") "
        "AND (SELECT COUNT(DISTINCT up.user_id) "
        "FROM user_progress up "
        "WHERE up.level_id = p.level_id "
        "AND up.user_id IN (%s, %s, %s, %s) "
        "AND up.status IN ('Unlocked', 'Completed')) = 4 "
        "ORDER BY p.id",
        tuple(player_ids)
    )
    candidates = cursor.fetchall()
    if not candidates:
        flash("No coding problem is accessible to all four players.")
        db.rollback()
        return redirect(url_for("team_battle", match_room_code=room_code))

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
            "SELECT status FROM matches WHERE id = %s",
            (match_id,)
        )
        existing_match = cursor.fetchone()
        if not existing_match or existing_match[0] != "Active":
            db.rollback()
            flash("The battle could not be started.")
            return redirect(url_for("team_battle", match_room_code=room_code))

    db.commit()
    session["team_battle_match_id"] = match_id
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

            if action in ("start_room", "start"):
                return start_team_battle_room(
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

                if team_match[3] == "Completed":
                    result_rows = get_battle_result(team_match[0])
                    team_a_score = sum(
                        int(row[6] or 0) for row in result_rows
                        if row[3] == "A"
                    )
                    team_b_score = sum(
                        int(row[6] or 0) for row in result_rows
                        if row[3] == "B"
                    )
                    team_room["result"] = {
                        "winner_side": result_rows[0][0] if result_rows else None,
                        "team_a_score": team_a_score,
                        "team_b_score": team_b_score,
                        "players": result_rows
                    }

                if team_match[3] == "Active":
                    cursor.execute(
                        "SELECT p.id, p.title, p.description, p.input_format, "
                        "p.output_format, p.constraints_text, p.starter_code "
                        "FROM matches m "
                        "JOIN problems p ON p.id = m.problem_id "
                        "WHERE m.id = %s",
                        (team_match[0],)
                    )
                    problem = cursor.fetchone()
                    if not problem:
                        flash("The battle problem is unavailable.")
                        return redirect(url_for("team_battle"))

                    cursor.execute(
                        "SELECT input_data, expected_output "
                        "FROM test_cases "
                        "WHERE problem_id = %s AND is_hidden = FALSE "
                        "ORDER BY id",
                        (problem[0],)
                    )
                    visible_test_cases = cursor.fetchall()
                    battle_timer = get_battle_timer(
                        team_match[0],
                        current_user_id
                    )
                    if not battle_timer:
                        flash("The battle timer is unavailable.")
                        return redirect(url_for("team_battle"))

                    cursor.execute(
                        "SELECT mp.side, mp.user_id, u.username, mp.score, "
                        "mp.attempts, mp.completion_time "
                        "FROM match_players mp "
                        "JOIN users u ON u.id = mp.user_id "
                        "WHERE mp.match_id = %s "
                        "ORDER BY mp.side ASC, mp.user_id ASC",
                        (team_match[0],)
                    )
                    score_players = cursor.fetchall()
                    team_a_score = sum(
                        int(row[3] or 0) for row in score_players
                        if row[0] == "A"
                    )
                    team_b_score = sum(
                        int(row[3] or 0) for row in score_players
                        if row[0] == "B"
                    )

                    battle_players = [
                        (row[0], row[1], row[2])
                        for row in score_players
                    ]
                    return render_template(
                        "coding.html",
                        battle_mode=True,
                        battle_room={
                            "room_code": team_match[1],
                            "status": team_match[3],
                            "match_type": "2v2",
                            "players": battle_players
                        },
                        battle_problem=problem,
                        visible_test_cases=visible_test_cases,
                        battle_timer=battle_timer,
                        battle_score={
                            "players": score_players,
                            "team_a": team_a_score,
                            "team_b": team_b_score
                        },
                        level=None,
                        lessons=[],
                        problems=[],
                        test_cases=[],
                        challenge_deadline=None,
                        challenge_expired=False
                    )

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
    if "user_id" not in session:
        return redirect(url_for("login"))

    match_type = request.args.get("match_type", "all").strip().lower()
    result_filter = request.args.get("result", "all").strip().lower()

    allowed_match_types = {"all", "1v1", "2v2"}
    allowed_results = {"all", "win", "loss", "draw"}
    if match_type not in allowed_match_types:
        match_type = "all"
    if result_filter not in allowed_results:
        result_filter = "all"

    db = None
    cursor = None
    try:
        db = get_db()
        cursor = db.cursor()
        current_user_id = session["user_id"]

        cursor.execute(
            "SELECT COUNT(*), "
            "SUM(CASE WHEN mp.result = 'Win' THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN mp.result = 'Loss' THEN 1 ELSE 0 END), "
            "SUM(CASE WHEN mp.result = 'Draw' THEN 1 ELSE 0 END) "
            "FROM matches m "
            "JOIN match_players mp "
            "ON mp.match_id = m.id AND mp.user_id = %s "
            "WHERE m.status = 'Completed'",
            (current_user_id,)
        )
        summary_row = cursor.fetchone()
        total_completed = int(summary_row[0] or 0)
        total_wins = int(summary_row[1] or 0)
        total_losses = int(summary_row[2] or 0)
        total_draws = int(summary_row[3] or 0)
        win_rate = (
            round((total_wins * 100.0) / total_completed, 1)
            if total_completed > 0
            else 0.0
        )

        query = (
            "SELECT m.id, m.match_type, "
            "COALESCE(p.title, 'Unknown Problem'), "
            "mp.score, mp.attempts, mp.completion_time, mp.result, "
            "COALESCE(m.end_time, m.created_at), "
            "COALESCE(( "
            "SELECT xt.xp_amount "
            "FROM xp_transactions xt "
            "WHERE xt.user_id = mp.user_id "
            "AND xt.source = 'battle' "
            "AND xt.source_reference = CONCAT('match_', m.id) "
            "LIMIT 1 "
            "), 0), "
            "CASE WHEN m.match_type = '1v1' THEN ( "
            "SELECT u.username "
            "FROM match_players opponent "
            "JOIN users u ON u.id = opponent.user_id "
            "WHERE opponent.match_id = m.id "
            "AND opponent.user_id <> mp.user_id "
            "LIMIT 1 "
            ") ELSE ( "
            "SELECT tm.team_name "
            "FROM match_players own_team "
            "JOIN teams tm ON tm.id = own_team.team_id "
            "WHERE own_team.match_id = m.id "
            "AND own_team.user_id = mp.user_id "
            "LIMIT 1 "
            ") END, "
            "CASE WHEN m.match_type = '2v2' THEN ( "
            "SELECT u.username "
            "FROM match_players teammate "
            "JOIN users u ON u.id = teammate.user_id "
            "WHERE teammate.match_id = m.id "
            "AND teammate.team_id = mp.team_id "
            "AND teammate.user_id <> mp.user_id "
            "LIMIT 1 "
            ") ELSE NULL END, "
            "CASE WHEN m.match_type = '2v2' THEN ( "
            "SELECT tm.team_name "
            "FROM match_players opponent_team "
            "JOIN teams tm ON tm.id = opponent_team.team_id "
            "WHERE opponent_team.match_id = m.id "
            "AND opponent_team.side <> mp.side "
            "LIMIT 1 "
            ") ELSE NULL END, "
            "CASE WHEN m.match_type = '2v2' THEN ( "
            "SELECT COALESCE(SUM(team_player.score), 0) "
            "FROM match_players team_player "
            "WHERE team_player.match_id = m.id "
            "AND team_player.team_id = mp.team_id "
            ") ELSE NULL END, "
            "CASE WHEN m.match_type = '2v2' THEN ( "
            "SELECT COALESCE(SUM(opponent_player.score), 0) "
            "FROM match_players opponent_player "
            "WHERE opponent_player.match_id = m.id "
            "AND opponent_player.side <> mp.side "
            ") ELSE NULL END "
            "FROM matches m "
            "JOIN match_players mp "
            "ON mp.match_id = m.id AND mp.user_id = %s "
            "LEFT JOIN problems p ON p.id = m.problem_id "
            "WHERE m.status = 'Completed'"
        )
        parameters = [current_user_id]

        if match_type != "all":
            query += " AND m.match_type = %s"
            parameters.append(match_type)

        if result_filter != "all":
            query += " AND mp.result = %s"
            parameters.append(result_filter.title())

        query += " ORDER BY COALESCE(m.end_time, m.created_at) DESC, m.id DESC"
        cursor.execute(query, tuple(parameters))
        rows = cursor.fetchall()

        history_records = []
        for row in rows:
            history_records.append({
                "match_id": row[0],
                "match_type": row[1],
                "problem_title": row[2],
                "score": int(row[3] or 0),
                "attempts": int(row[4] or 0),
                "completion_time": row[5],
                "result": row[6],
                "completed_at": row[7],
                "earned_xp": int(row[8] or 0),
                "opponent_or_team": row[9],
                "teammate": row[10],
                "opponent_team": row[11],
                "team_score": row[12],
                "opponent_team_score": row[13]
            })

        return render_template(
            "history.html",
            history_records=history_records,
            performance_summary={
                "total_completed": total_completed,
                "wins": total_wins,
                "losses": total_losses,
                "draws": total_draws,
                "win_rate": win_rate
            },
            selected_match_type=match_type,
            selected_result=result_filter
        )
    except Exception:
        if db:
            db.rollback()
        flash("Unable to load match history.")
        return render_template(
            "history.html",
            history_records=[],
            performance_summary={
                "total_completed": 0,
                "wins": 0,
                "losses": 0,
                "draws": 0,
                "win_rate": 0.0
            },
            selected_match_type=match_type,
            selected_result=result_filter
        )
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/history/<int:match_id>")
def match_history_details(match_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None
    try:
        db = get_db()
        cursor = db.cursor()
        current_user_id = session["user_id"]

        cursor.execute(
            "SELECT m.id, m.match_type, "
            "COALESCE(p.title, 'Unknown Problem'), "
            "m.status, COALESCE(m.end_time, m.created_at), "
            "mp.score, mp.attempts, mp.completion_time, mp.result, "
            "COALESCE(( "
            "SELECT xt.xp_amount "
            "FROM xp_transactions xt "
            "WHERE xt.user_id = %s "
            "AND xt.source = 'battle' "
            "AND xt.source_reference = CONCAT('match_', m.id) "
            "LIMIT 1 "
            "), 0) "
            "FROM matches m "
            "JOIN match_players mp "
            "ON mp.match_id = m.id AND mp.user_id = %s "
            "LEFT JOIN problems p ON p.id = m.problem_id "
            "WHERE m.id = %s",
            (current_user_id, current_user_id, match_id)
        )
        match_row = cursor.fetchone()

        if not match_row:
            return "Match not found or access denied", 403
        if match_row[3] != "Completed":
            return "Match details are available only after completion", 403

        cursor.execute(
            "SELECT mp.side, u.username, mp.score, mp.attempts, "
            "mp.completion_time, mp.result, "
            "CASE WHEN m.match_type = '2v2' THEN tm.team_name ELSE NULL END "
            "FROM matches m "
            "JOIN match_players mp ON mp.match_id = m.id "
            "JOIN users u ON u.id = mp.user_id "
            "LEFT JOIN teams tm ON tm.id = mp.team_id "
            "WHERE m.id = %s "
            "ORDER BY mp.side ASC, u.username ASC",
            (match_id,)
        )
        participant_rows = cursor.fetchall()

        team_a_score = 0
        team_b_score = 0
        for participant in participant_rows:
            if participant[0] == "A":
                team_a_score += int(participant[2] or 0)
            elif participant[0] == "B":
                team_b_score += int(participant[2] or 0)

        cursor.execute(
            "SELECT attempt_number, status, passed_test_cases, "
            "total_test_cases, points, submitted_at, code "
            "FROM submissions "
            "WHERE match_id = %s AND user_id = %s "
            "ORDER BY attempt_number ASC, submitted_at ASC, id ASC",
            (match_id, current_user_id)
        )
        submission_rows = cursor.fetchall()

        detail_match = {
            "match_id": match_row[0],
            "match_type": match_row[1],
            "problem_title": match_row[2],
            "completed_at": match_row[4],
            "score": int(match_row[5] or 0),
            "attempts": int(match_row[6] or 0),
            "completion_time": match_row[7],
            "result": match_row[8],
            "earned_xp": int(match_row[9] or 0),
            "participants": [
                {
                    "side": row[0],
                    "username": row[1],
                    "score": int(row[2] or 0),
                    "attempts": int(row[3] or 0),
                    "completion_time": row[4],
                    "result": row[5],
                    "team_name": row[6]
                }
                for row in participant_rows
            ],
            "team_a_score": team_a_score,
            "team_b_score": team_b_score
        }
        submissions = [
            {
                "attempt_number": int(row[0] or 0),
                "status": row[1],
                "passed_test_cases": int(row[2] or 0),
                "total_test_cases": int(row[3] or 0),
                "points": int(row[4] or 0),
                "submitted_at": row[5],
                "code": row[6] or ""
            }
            for row in submission_rows
        ]

        return render_template(
            "history.html",
            history_records=[],
            performance_summary={
                "total_completed": 0,
                "wins": 0,
                "losses": 0,
                "draws": 0,
                "win_rate": 0.0
            },
            selected_match_type="all",
            selected_result="all",
            detail_match=detail_match,
            submissions=submissions
        )
    except Exception:
        if db:
            db.rollback()
        flash("Unable to load match details.")
        return redirect(url_for("history"))
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route("/admin")
def admin():
    if "user_id" not in session:
        return redirect(url_for("login"))

    db = None
    cursor = None
    try:
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "SELECT role FROM users WHERE id = %s",
            (session["user_id"],)
        )
        role_row = cursor.fetchone()
        if not role_row or role_row[0] != "admin":
            return "Forbidden", 403

        cursor.execute(
            "SELECT "
            "(SELECT COUNT(*) FROM users), "
            "(SELECT COUNT(*) FROM levels), "
            "(SELECT COUNT(*) FROM problems), "
            "(SELECT COUNT(*) FROM submissions), "
            "(SELECT COUNT(*) FROM submissions WHERE status = 'Accepted'), "
            "(SELECT COUNT(*) FROM matches), "
            "(SELECT COUNT(*) FROM matches WHERE status = 'Active'), "
            "(SELECT COUNT(*) FROM matches WHERE status = 'Completed'), "
            "(SELECT COUNT(*) FROM matches WHERE status = 'Cancelled'), "
            "(SELECT COUNT(*) FROM matches WHERE match_type = '1v1'), "
            "(SELECT COUNT(*) FROM matches WHERE match_type = '2v2'), "
            "(SELECT COUNT(*) FROM achievements)"
        )
        counts = cursor.fetchone()
        admin_stats = {
            "total_users": int(counts[0] or 0),
            "total_levels": int(counts[1] or 0),
            "total_problems": int(counts[2] or 0),
            "total_submissions": int(counts[3] or 0),
            "accepted_submissions": int(counts[4] or 0),
            "total_battles": int(counts[5] or 0),
            "active_battles": int(counts[6] or 0),
            "completed_battles": int(counts[7] or 0),
            "cancelled_battles": int(counts[8] or 0),
            "total_1v1": int(counts[9] or 0),
            "total_2v2": int(counts[10] or 0),
            "achievement_definitions": int(counts[11] or 0)
        }

        search = request.args.get("search", "").strip()
        role_filter = request.args.get("role", "all").strip().lower()
        if role_filter not in ("all", "user", "admin"):
            role_filter = "all"

        user_query = (
            "SELECT u.id, u.name, u.username, u.email, u.role, u.created_at, "
            "COALESCE(l.level_number, 0), "
            "COALESCE(s.total_xp, 0), COALESCE(s.player_rank, 'Unknown'), "
            "COALESCE(s.wins, 0), COALESCE(s.losses, 0), COALESCE(s.draws, 0) "
            "FROM users u "
            "LEFT JOIN user_stats s ON s.user_id = u.id "
            "LEFT JOIN levels l ON l.id = s.current_level "
            "WHERE 1 = 1"
        )
        user_parameters = []

        if search:
            user_query += " AND (u.name LIKE %s OR u.username LIKE %s)"
            search_pattern = "%" + search + "%"
            user_parameters.extend([search_pattern, search_pattern])
        if role_filter != "all":
            user_query += " AND u.role = %s"
            user_parameters.append(role_filter)

        user_query += " ORDER BY u.id ASC"
        cursor.execute(user_query, tuple(user_parameters))
        user_rows = cursor.fetchall()

        users = [
            {
                "id": row[0],
                "name": row[1],
                "username": row[2],
                "email": row[3],
                "role": row[4],
                "created_at": row[5],
                "current_level": int(row[6] or 0),
                "total_xp": int(row[7] or 0),
                "player_rank": row[8],
                "wins": int(row[9] or 0),
                "losses": int(row[10] or 0),
                "draws": int(row[11] or 0)
            }
            for row in user_rows
        ]

        problem_search = request.args.get("problem_search", "").strip()
        level_filter = request.args.get("level_filter", "all").strip()
        difficulty_filter = request.args.get("difficulty_filter", "all").strip()

        cursor.execute(
            "SELECT id, level_number, title, difficulty "
            "FROM levels ORDER BY level_number ASC"
        )
        level_rows = cursor.fetchall()
        levels = [
            {
                "id": row[0],
                "level_number": int(row[1]),
                "title": row[2],
                "difficulty": row[3]
            }
            for row in level_rows
        ]

        valid_level_numbers = {str(level["level_number"]) for level in levels}
        if level_filter not in valid_level_numbers:
            level_filter = "all"
        allowed_difficulties = {
            "Beginner", "Easy", "Intermediate", "Advanced", "Expert", "Master"
        }
        if difficulty_filter not in allowed_difficulties:
            difficulty_filter = "all"

        content_query = (
            "SELECT l.id, l.level_number, l.title, l.difficulty, "
            "ls.id, ls.title, ls.content, ls.example_code, "
            "p.id, p.title, p.description, p.input_format, p.output_format, "
            "p.constraints_text, p.starter_code "
            "FROM levels l "
            "LEFT JOIN lessons ls ON ls.level_id = l.id "
            "LEFT JOIN problems p ON p.level_id = l.id "
            "WHERE 1 = 1"
        )
        content_parameters = []
        if level_filter != "all":
            content_query += " AND l.level_number = %s"
            content_parameters.append(int(level_filter))
        if difficulty_filter != "all":
            content_query += " AND l.difficulty = %s"
            content_parameters.append(difficulty_filter)
        if problem_search:
            content_query += " AND (p.title LIKE %s OR l.title LIKE %s)"
            problem_pattern = "%" + problem_search + "%"
            content_parameters.extend([problem_pattern, problem_pattern])
        content_query += " ORDER BY l.level_number ASC, p.id ASC"
        cursor.execute(content_query, tuple(content_parameters))
        content_rows = cursor.fetchall()

        content_by_level = {}
        for row in content_rows:
            level_id = row[0]
            level_entry = content_by_level.setdefault(level_id, {
                "id": level_id,
                "level_number": int(row[1]),
                "title": row[2],
                "difficulty": row[3],
                "lessons": {},
                "problems": {}
            })

            lesson_id = row[4]
            if lesson_id is not None:
                level_entry["lessons"][lesson_id] = {
                    "id": lesson_id,
                    "title": row[5],
                    "content": row[6],
                    "example_code": row[7]
                }

            problem_id = row[8]
            if problem_id is not None:
                level_entry["problems"][problem_id] = {
                    "id": problem_id,
                    "title": row[9],
                    "description": row[10],
                    "input_format": row[11],
                    "output_format": row[12],
                    "constraints_text": row[13],
                    "starter_code": row[14],
                    "test_cases": [],
                    "active_battle": False
                }

        for level_entry in content_by_level.values():
            for problem in level_entry["problems"].values():
                cursor.execute(
                    "SELECT id, input_data, expected_output, is_hidden "
                    "FROM test_cases "
                    "WHERE problem_id = %s "
                    "ORDER BY is_hidden ASC, id ASC",
                    (problem["id"],)
                )
                problem["test_cases"] = [
                    {
                        "id": test_row[0],
                        "input_data": test_row[1],
                        "expected_output": test_row[2],
                        "is_hidden": bool(test_row[3])
                    }
                    for test_row in cursor.fetchall()
                ]
                cursor.execute(
                    "SELECT COUNT(*) FROM matches "
                    "WHERE problem_id = %s AND status = 'Active'",
                    (problem["id"],)
                )
                problem["active_battle"] = cursor.fetchone()[0] > 0

        for level_entry in content_by_level.values():
            cursor.execute(
                "SELECT id, question, game_type, time_limit, reward_seconds "
                "FROM mind_games "
                "WHERE level_id = %s "
                "ORDER BY id ASC",
                (level_entry["id"],)
            )
            level_entry["brain_games"] = []
            for game_row in cursor.fetchall():
                cursor.execute(
                    "SELECT id, option_text, is_correct "
                    "FROM mind_game_options "
                    "WHERE game_id = %s "
                    "ORDER BY id ASC",
                    (game_row[0],)
                )
                level_entry["brain_games"].append({
                    "id": game_row[0],
                    "question": game_row[1],
                    "game_type": game_row[2],
                    "time_limit": game_row[3],
                    "reward_seconds": game_row[4],
                    "options": [
                        {
                            "id": option_row[0],
                            "option_text": option_row[1],
                            "is_correct": bool(option_row[2])
                        }
                        for option_row in cursor.fetchall()
                    ]
                })

        content_levels = list(content_by_level.values())
        content_levels.sort(key=lambda level: level["level_number"])

        battle_type = request.args.get("battle_type", "all").strip()
        battle_status = request.args.get("battle_status", "all").strip()
        if battle_type not in ("all", "1v1", "2v2"):
            battle_type = "all"
        if battle_status not in ("all", "Waiting", "Active", "Completed", "Cancelled"):
            battle_status = "all"

        battle_query = (
            "SELECT m.id, m.room_code, m.match_type, "
            "COALESCE(p.title, 'Unknown Problem'), m.status, "
            "m.start_time, m.end_time, m.winner_side, m.created_at "
            "FROM matches m "
            "LEFT JOIN problems p ON p.id = m.problem_id "
            "WHERE 1 = 1"
        )
        battle_parameters = []
        if battle_type != "all":
            battle_query += " AND m.match_type = %s"
            battle_parameters.append(battle_type)
        if battle_status != "all":
            battle_query += " AND m.status = %s"
            battle_parameters.append(battle_status)
        battle_query += (
            " ORDER BY COALESCE(m.end_time, m.start_time, m.created_at) DESC, "
            "m.id DESC"
        )
        cursor.execute(battle_query, tuple(battle_parameters))
        battle_rows = cursor.fetchall()

        battles = []
        for match_row in battle_rows:
            cursor.execute(
                "SELECT mp.side, u.username, tm.team_name, mp.score, mp.attempts, "
                "mp.completion_time, mp.result "
                "FROM match_players mp "
                "JOIN users u ON u.id = mp.user_id "
                "LEFT JOIN teams tm ON tm.id = mp.team_id "
                "WHERE mp.match_id = %s "
                "ORDER BY mp.side ASC, u.username ASC",
                (match_row[0],)
            )
            participant_rows = cursor.fetchall()
            participants = [
                {
                    "side": participant_row[0],
                    "username": participant_row[1],
                    "team_name": participant_row[2],
                    "score": int(participant_row[3] or 0),
                    "attempts": int(participant_row[4] or 0),
                    "completion_time": participant_row[5],
                    "result": participant_row[6]
                }
                for participant_row in participant_rows
            ]
            team_a_score = sum(
                participant["score"] for participant in participants
                if participant["side"] == "A"
            )
            team_b_score = sum(
                participant["score"] for participant in participants
                if participant["side"] == "B"
            )
            winner_side = match_row[7]
            winner = "-"
            if winner_side == "Draw":
                winner = "Draw"
            elif winner_side in ("A", "B"):
                winner_participants = [
                    participant for participant in participants
                    if participant["side"] == winner_side
                ]
                if match_row[2] == "2v2" and winner_participants:
                    winner = winner_participants[0]["team_name"] or "Team " + winner_side
                elif winner_participants:
                    winner = winner_participants[0]["username"]

            battles.append({
                "match_id": match_row[0],
                "room_code": match_row[1],
                "match_type": match_row[2],
                "problem_title": match_row[3],
                "status": match_row[4],
                "start_time": match_row[5],
                "end_time": match_row[6],
                "winner": winner,
                "winner_side": winner_side,
                "participants": participants,
                "team_a_score": team_a_score,
                "team_b_score": team_b_score
            })

        submission_username = request.args.get("submission_username", "").strip()
        submission_type = request.args.get("submission_type", "all").strip()
        submission_status = request.args.get("submission_status", "all").strip()
        if submission_type not in ("all", "self", "multiplayer"):
            submission_type = "all"

        cursor.execute(
            "SELECT DISTINCT status FROM submissions ORDER BY status ASC"
        )
        submission_statuses = [row[0] for row in cursor.fetchall()]
        if submission_status not in ["all"] + submission_statuses:
            submission_status = "all"

        submission_query = (
            "SELECT u.username, p.title, "
            "CASE WHEN s.match_id IS NULL THEN 'Self-learning' "
            "ELSE 'Multiplayer' END, "
            "s.attempt_number, s.status, s.passed_test_cases, "
            "s.total_test_cases, s.points, s.submitted_at, s.code "
            "FROM submissions s "
            "JOIN users u ON u.id = s.user_id "
            "LEFT JOIN problems p ON p.id = s.problem_id "
            "WHERE 1 = 1"
        )
        submission_parameters = []
        if submission_username:
            submission_query += " AND u.username LIKE %s"
            submission_parameters.append("%" + submission_username + "%")
        if submission_type == "self":
            submission_query += " AND s.match_id IS NULL"
        elif submission_type == "multiplayer":
            submission_query += " AND s.match_id IS NOT NULL"
        if submission_status != "all":
            submission_query += " AND s.status = %s"
            submission_parameters.append(submission_status)
        submission_query += (
            " ORDER BY s.submitted_at DESC, s.id DESC"
        )
        cursor.execute(submission_query, tuple(submission_parameters))
        submission_rows = cursor.fetchall()
        submissions = [
            {
                "username": row[0],
                "problem_title": row[1] or "Unknown Problem",
                "submission_type": row[2],
                "attempt_number": int(row[3] or 0),
                "status": row[4],
                "passed_test_cases": int(row[5] or 0),
                "total_test_cases": int(row[6] or 0),
                "points": int(row[7] or 0),
                "submitted_at": row[8],
                "code": row[9] or ""
            }
            for row in submission_rows
        ]

        submission_total = int(admin_stats["total_submissions"] or 0)
        submission_accepted = int(admin_stats["accepted_submissions"] or 0)
        submission_success_rate = (
            (submission_accepted * 100.0 / submission_total)
            if submission_total > 0 else 0.0
        )

        return render_template(
            "admin.html",
            admin_stats=admin_stats,
            users=users,
            search=search,
            role_filter=role_filter,
            levels=levels,
            content_levels=content_levels,
            problem_search=problem_search,
            level_filter=level_filter,
            difficulty_filter=difficulty_filter,
            battles=battles,
            battle_type=battle_type,
            battle_status=battle_status,
            submissions=submissions,
            submission_username=submission_username,
            submission_type=submission_type,
            submission_status=submission_status,
            submission_statuses=submission_statuses,
            submission_total=submission_total,
            submission_accepted=submission_accepted,
            submission_success_rate=submission_success_rate
        )
    except Exception:
        flash("Unable to load the admin dashboard.")
        return render_template(
            "admin.html",
            admin_stats=None,
            battles=[],
            battle_type="all",
            battle_status="all",
            submissions=[],
            submission_username="",
            submission_type="all",
            submission_status="all",
            submission_statuses=[],
            submission_total=0,
            submission_accepted=0,
            submission_success_rate=0.0
        )
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


def require_admin_role():
    if "user_id" not in session:
        return None
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT role FROM users WHERE id = %s",
            (session["user_id"],)
        )
        role_row = cursor.fetchone()
        return role_row[0] if role_row else None
    finally:
        cursor.close()
        db.close()


@app.route("/admin/lesson/<int:lesson_id>/update", methods=["POST"])
def admin_update_lesson(lesson_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    if require_admin_role() != "admin":
        return "Forbidden", 403

    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    example_code = request.form.get("example_code", "").strip()
    if not title or len(title) > 100:
        flash("Lesson title is required and must be at most 100 characters.")
        return redirect(url_for("admin"))
    if not content:
        flash("Lesson content is required.")
        return redirect(url_for("admin"))
    if len(content) > 50000 or len(example_code) > 50000:
        flash("Lesson content or example code is too long.")
        return redirect(url_for("admin"))

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "UPDATE lessons "
            "SET title = %s, content = %s, example_code = %s "
            "WHERE id = %s",
            (title, content, example_code, lesson_id)
        )
        if cursor.rowcount != 1:
            db.rollback()
            flash("Lesson not found.")
            return redirect(url_for("admin"))
        db.commit()
        flash("Lesson updated successfully.")
    except Exception:
        db.rollback()
        flash("Unable to update the lesson.")
    finally:
        cursor.close()
        db.close()
    return redirect(url_for("admin"))


@app.route("/admin/problem/<int:problem_id>/update", methods=["POST"])
def admin_update_problem(problem_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    if require_admin_role() != "admin":
        return "Forbidden", 403

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    starter_code = request.form.get("starter_code", "").strip()
    if not title or len(title) > 100:
        flash("Problem title is required and must be at most 100 characters.")
        return redirect(url_for("admin"))
    if not description:
        flash("Problem description is required.")
        return redirect(url_for("admin"))
    if len(description) > 50000 or len(starter_code) > 50000:
        flash("Problem description or starter code is too long.")
        return redirect(url_for("admin"))

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT COUNT(*) FROM matches "
            "WHERE problem_id = %s AND status = 'Active'",
            (problem_id,)
        )
        if cursor.fetchone()[0] > 0:
            db.rollback()
            flash("Problem changes are blocked while an associated battle is active.")
            return redirect(url_for("admin"))

        cursor.execute(
            "UPDATE problems "
            "SET title = %s, description = %s, starter_code = %s "
            "WHERE id = %s",
            (title, description, starter_code, problem_id)
        )
        if cursor.rowcount != 1:
            db.rollback()
            flash("Coding problem not found.")
            return redirect(url_for("admin"))
        db.commit()
        flash("Coding problem updated successfully.")
    except Exception:
        db.rollback()
        flash("Unable to update the coding problem.")
    finally:
        cursor.close()
        db.close()
    return redirect(url_for("admin"))


if __name__ == "__main__":
    start_battle_deadline_worker(debug_mode=True)
    app.run(debug=True)
else:
    start_battle_deadline_worker(debug_mode=False)
    