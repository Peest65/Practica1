import os
import sqlite3
from datetime import datetime
from flask import Flask, g, redirect, render_template, request, url_for, flash

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-practice-secret-key")
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "polls.db")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS polls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL UNIQUE,
            question TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (post_id) REFERENCES posts (id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS poll_options (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            poll_id INTEGER NOT NULL,
            option_text TEXT NOT NULL,
            position INTEGER NOT NULL,
            FOREIGN KEY (poll_id) REFERENCES polls (id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS poll_votes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            poll_id INTEGER NOT NULL,
            option_id INTEGER NOT NULL,
            voter_nick TEXT NOT NULL,
            voted_at TEXT NOT NULL,
            UNIQUE (poll_id, voter_nick),
            FOREIGN KEY (poll_id) REFERENCES polls (id) ON DELETE CASCADE,
            FOREIGN KEY (option_id) REFERENCES poll_options (id) ON DELETE CASCADE
        );
        """
    )
    db.commit()


def current_user():
    return request.args.get("user", "").strip() or request.form.get("user", "").strip()


def validate_options(raw_options):
    cleaned = [opt.strip() for opt in raw_options if opt and opt.strip()]
    if len(cleaned) < 2 or len(cleaned) > 4:
        return None, "Опрос должен содержать от 2 до 4 непустых вариантов ответа."
    if len(set(opt.lower() for opt in cleaned)) != len(cleaned):
        return None, "Варианты ответа не должны дублироваться."
    return cleaned, None


def enrich_posts(db, user):
    posts = db.execute("SELECT * FROM posts ORDER BY id DESC").fetchall()
    result = []
    for post in posts:
        poll = db.execute("SELECT * FROM polls WHERE post_id = ?", (post["id"],)).fetchone()
        poll_data = None
        if poll:
            options = db.execute(
                """
                SELECT po.id, po.option_text, po.position, COUNT(pv.id) AS votes_count
                FROM poll_options po
                LEFT JOIN poll_votes pv ON pv.option_id = po.id
                WHERE po.poll_id = ?
                GROUP BY po.id
                ORDER BY po.position ASC
                """,
                (poll["id"],),
            ).fetchall()
            total_votes = sum(o["votes_count"] for o in options)
            user_vote = None
            if user:
                vote_row = db.execute(
                    "SELECT option_id FROM poll_votes WHERE poll_id = ? AND voter_nick = ?",
                    (poll["id"], user),
                ).fetchone()
                if vote_row:
                    user_vote = vote_row["option_id"]
            poll_data = {
                "id": poll["id"],
                "question": poll["question"],
                "options": options,
                "total_votes": total_votes,
                "user_vote": user_vote,
                "can_edit": (user == post["author"] and total_votes == 0),
                "is_author": (user == post["author"]),
            }
        result.append({"post": post, "poll": poll_data})
    return result


@app.route("/")
def index():
    init_db()
    user = current_user()
    db = get_db()
    feed = enrich_posts(db, user)
    return render_template("index.html", feed=feed, user=user)


@app.route("/login", methods=["POST"])
def login():
    nick = request.form.get("nickname", "").strip()
    if not nick:
        flash("Введите никнейм для входа.", "error")
        return redirect(url_for("index"))
    return redirect(url_for("index", user=nick))


@app.route("/posts/create", methods=["POST"])
def create_post():
    init_db()
    user = current_user()
    if not user:
        flash("Сначала укажите никнейм.", "error")
        return redirect(url_for("index"))

    title = request.form.get("title", "").strip()
    body = request.form.get("body", "").strip()
    if not title or not body:
        flash("Заголовок и текст публикации обязательны.", "error")
        return redirect(url_for("index", user=user))

    db = get_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = db.execute(
        "INSERT INTO posts (author, title, body, created_at) VALUES (?, ?, ?, ?)",
        (user, title, body, now),
    )
    post_id = cur.lastrowid

    poll_question = request.form.get("poll_question", "").strip()
    raw_options = request.form.getlist("options[]")
    if poll_question or any(o.strip() for o in raw_options):
        if not poll_question:
            db.rollback()
            flash("Укажите вопрос опроса.", "error")
            return redirect(url_for("index", user=user))
        cleaned, err = validate_options(raw_options)
        if err:
            db.rollback()
            flash(err, "error")
            return redirect(url_for("index", user=user))
        p_cur = db.execute(
            "INSERT INTO polls (post_id, question, created_at) VALUES (?, ?, ?)",
            (post_id, poll_question, now),
        )
        poll_id = p_cur.lastrowid
        for idx, text in enumerate(cleaned, start=1):
            db.execute(
                "INSERT INTO poll_options (poll_id, option_text, position) VALUES (?, ?, ?)",
                (poll_id, text, idx),
            )

    db.commit()
    flash("Публикация успешно создана.", "success")
    return redirect(url_for("index", user=user))


@app.route("/polls/<int:poll_id>/vote", methods=["POST"])
def vote_poll(poll_id):
    init_db()
    user = current_user()
    if not user:
        flash("Для голосования необходимо войти под никнеймом.", "error")
        return redirect(url_for("index"))

    option_id = request.form.get("option_id", type=int)
    if not option_id:
        flash("Выберите вариант ответа.", "error")
        return redirect(url_for("index", user=user))

    db = get_db()
    poll = db.execute("SELECT * FROM polls WHERE id = ?", (poll_id,)).fetchone()
    if not poll:
        flash("Опрос не найден.", "error")
        return redirect(url_for("index", user=user))

    option = db.execute(
        "SELECT * FROM poll_options WHERE id = ? AND poll_id = ?",
        (option_id, poll_id),
    ).fetchone()
    if not option:
        flash("Некорректный вариант ответа.", "error")
        return redirect(url_for("index", user=user))

    existing = db.execute(
        "SELECT id FROM poll_votes WHERE poll_id = ? AND voter_nick = ?",
        (poll_id, user),
    ).fetchone()
    if existing:
        flash("Вы уже проголосовали в этом опросе. Повторное голосование запрещено.", "error")
        return redirect(url_for("index", user=user))

    db.execute(
        "INSERT INTO poll_votes (poll_id, option_id, voter_nick, voted_at) VALUES (?, ?, ?, ?)",
        (poll_id, option_id, user, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    db.commit()
    flash("Ваш голос учтён.", "success")
    return redirect(url_for("index", user=user))


@app.route("/polls/<int:poll_id>/edit", methods=["POST"])
def edit_poll(poll_id):
    init_db()
    user = current_user()
    if not user:
        flash("Необходимо указать никнейм.", "error")
        return redirect(url_for("index"))

    db = get_db()
    row = db.execute(
        """
        SELECT polls.id AS poll_id, posts.author AS author
        FROM polls
        JOIN posts ON posts.id = polls.post_id
        WHERE polls.id = ?
        """,
        (poll_id,),
    ).fetchone()

    if not row:
        flash("Опрос не найден.", "error")
        return redirect(url_for("index", user=user))

    if row["author"] != user:
        flash("Редактировать опрос может только автор публикации.", "error")
        return redirect(url_for("index", user=user))

    votes_count = db.execute(
        "SELECT COUNT(*) AS cnt FROM poll_votes WHERE poll_id = ?", (poll_id,)
    ).fetchone()["cnt"]
    if votes_count > 0:
        flash("Редактирование запрещено: в опросе уже есть голоса.", "error")
        return redirect(url_for("index", user=user))

    question = request.form.get("question", "").strip()
    raw_options = request.form.getlist("options[]")
    if not question:
        flash("Вопрос опроса не может быть пустым.", "error")
        return redirect(url_for("index", user=user))

    cleaned, err = validate_options(raw_options)
    if err:
        flash(err, "error")
        return redirect(url_for("index", user=user))

    db.execute("UPDATE polls SET question = ? WHERE id = ?", (question, poll_id))
    db.execute("DELETE FROM poll_options WHERE poll_id = ?", (poll_id,))
    for idx, text in enumerate(cleaned, start=1):
        db.execute(
            "INSERT INTO poll_options (poll_id, option_text, position) VALUES (?, ?, ?)",
            (poll_id, text, idx),
        )
    db.commit()
    flash("Опрос обновлён.", "success")
    return redirect(url_for("index", user=user))


@app.route("/polls/<int:poll_id>/delete", methods=["POST"])
def delete_poll(poll_id):
    init_db()
    user = current_user()
    db = get_db()
    row = db.execute(
        """
        SELECT polls.id AS poll_id, posts.author AS author
        FROM polls
        JOIN posts ON posts.id = polls.post_id
        WHERE polls.id = ?
        """,
        (poll_id,),
    ).fetchone()
    if not row:
        flash("Опрос не найден.", "error")
        return redirect(url_for("index", user=user))
    if row["author"] != user:
        flash("Удалить опрос может только автор публикации.", "error")
        return redirect(url_for("index", user=user))

    db.execute("DELETE FROM polls WHERE id = ?", (poll_id,))
    db.commit()
    flash("Опрос удалён.", "success")
    return redirect(url_for("index", user=user))


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)
