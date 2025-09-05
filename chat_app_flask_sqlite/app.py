import os
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, login_required, logout_user, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash
from flask_socketio import SocketIO, join_room, leave_room, emit

# --------------------------
# App & Config
# --------------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///chat.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
socketio = SocketIO(app, manage_session=False)  # usa threading por padrão; eventlet é recomendado

# --------------------------
# Models
# --------------------------
class User(UserMixin, db.Model):
    __tablename__ = "usuario"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password: str):
        # força algoritmo compatível com Python 3.9
        self.password_hash = generate_password_hash(password, method="pbkdf2:sha256")

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Room(db.Model):
    __tablename__ = "sala"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("usuario.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Message(db.Model):
    __tablename__ = "mensagem"
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("sala.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("usuario.id"), nullable=False)
    content = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    # relationships
    room = db.relationship("Room", backref=db.backref("messages", lazy="dynamic"))
    user = db.relationship("User")
    

# --------------------------
# Auth
# --------------------------
@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# --------------------------
# Routes (Views)
# --------------------------
@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("rooms"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        action = request.form.get("action")
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if not username or not password:
            flash("Preencha usuário e senha.", "error")
            return redirect(url_for("login"))

        if action == "register":
            # criar usuário
            if User.query.filter_by(username=username).first():
                flash("Usuário já existe.", "error")
                return redirect(url_for("login"))
            user = User(username=username)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Cadastro realizado!", "success")
            return redirect(url_for("rooms"))
        else:
            # login
            user = User.query.filter_by(username=username).first()
            if not user or not user.check_password(password):
                flash("Usuário ou senha inválidos.", "error")
                return redirect(url_for("login"))
            login_user(user)
            flash("Login realizado!", "success")
            return redirect(url_for("rooms"))

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Você saiu.", "success")
    return redirect(url_for("login"))


@app.route("/rooms", methods=["GET", "POST"])
@login_required
def rooms():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("Informe um nome para a sala.", "error")
        elif Room.query.filter_by(name=name).first():
            flash("Já existe uma sala com esse nome.", "error")
        else:
            room = Room(name=name, created_by=current_user.id)
            db.session.add(room)
            db.session.commit()
            flash(f"Sala '{name}' criada!", "success")
            return redirect(url_for("rooms"))

    all_rooms = Room.query.order_by(Room.created_at.desc()).all()
    return render_template("rooms.html", rooms=all_rooms)


@app.route("/chat/<int:room_id>")
@login_required
def chat(room_id):
    room = db.session.get(Room, room_id)
    if not room:
        flash("Sala não encontrada.", "error")
        return redirect(url_for("rooms"))

    # carrega últimas mensagens
    msgs = (
        Message.query.filter_by(room_id=room_id)
        .order_by(Message.timestamp.asc())
        .limit(200)
        .all()
    )
    return render_template("chat.html", room=room, messages=msgs)


# --------------------------
# Socket.IO Events
# --------------------------
@socketio.on("join")
def on_join(data):
    room_id = int(data.get("room_id"))
    room_name = f"room_{room_id}"
    join_room(room_name)
    emit("user_event", {"msg": f"{current_user.username} entrou na sala."}, to=room_name)


@socketio.on("leave")
def on_leave(data):
    room_id = int(data.get("room_id"))
    room_name = f"room_{room_id}"
    leave_room(room_name)
    emit("user_event", {"msg": f"{current_user.username} saiu da sala."}, to=room_name)


@socketio.on("send_message")
def handle_send_message(data):
    room_id = int(data.get("room_id"))
    content = (data.get("content") or "").strip()
    if not content:
        return  # ignora vazio

    # salva no banco
    msg = Message(room_id=room_id, user_id=current_user.id, content=content)
    db.session.add(msg)
    db.session.commit()

    room_name = f"room_{room_id}"
    emit(
        "message",
        {
            "username": current_user.username,
            "content": content,
            "timestamp": msg.timestamp.strftime("%H:%M"),
        },
        to=room_name,
    )


# --------------------------
# Inicialização do banco
# --------------------------
def init_db_and_default_room():
    db.create_all()
    if not Room.query.filter_by(name="Geral").first():
        room = Room(name="Geral", created_by=None)
        db.session.add(room)
        db.session.commit()


with app.app_context():
    init_db_and_default_room()


if __name__ == "__main__":
    socketio.run(app, host="127.0.0.1", port=5000, debug=True)
