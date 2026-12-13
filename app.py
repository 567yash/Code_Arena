from flask import Flask, render_template
from database import get_db


app = Flask(__name__)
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


@app.route("/register")
def register():
    return render_template("register.html")


@app.route("/login")
def login():
    return render_template("login.html")


@app.route("/dashboard")
def dashboard():
    return render_template("dashboard.html")


@app.route("/profile")
def profile():
    return render_template("profile.html")


@app.route("/learning")
def learning():
    return render_template("learning.html")


@app.route("/levels")
def levels():
    return render_template("levels.html")


@app.route("/coding")
def coding():
    return render_template("coding.html")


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
