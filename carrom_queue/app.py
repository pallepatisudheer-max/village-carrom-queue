import hmac
import os
import socket
import uuid
from io import BytesIO
from urllib.parse import urlsplit, urlunsplit
from datetime import datetime, timezone, timedelta, date
from zoneinfo import ZoneInfo
from functools import wraps

from flask import Flask, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text

app = Flask(__name__)
os.makedirs(app.instance_path, exist_ok=True)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "development-only-change-me")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
database_url = os.environ.get("DATABASE_URL", "sqlite:///carrom_queue.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url
ADMIN_PIN = os.environ.get("ADMIN_PIN", "1234")
BOARD_NAME = os.environ.get("BOARD_NAME", "Village Carrom Queue")
INDIA_TZ = ZoneInfo("Asia/Kolkata")
DEFAULT_MATCH_MINUTES = int(os.environ.get("MATCH_MINUTES", "20"))
ALLOWED_MATCH_MINUTES = {15, 20, 25, 30}


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def format_india_time(value):
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(INDIA_TZ).strftime("%d %b %Y, %I:%M:%S %p IST")

app.jinja_env.filters["india_time"] = format_india_time
db = SQLAlchemy(app)


class Team(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    player_one = db.Column(db.String(40), nullable=False)
    player_two = db.Column(db.String(40), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    status = db.Column(db.String(16), nullable=False, default="queued", index=True)
    started_at = db.Column(db.DateTime, nullable=True)
    duration_minutes = db.Column(db.Integer, nullable=False, default=DEFAULT_MATCH_MINUTES)
    device_key = db.Column(db.String(64), nullable=True, index=True)
    late_entry = db.Column(db.Boolean, nullable=False, default=False, index=True)

    def as_dict(self, position=None):
        def iso(value):
            return value.isoformat() + "Z" if value else None
        end = self.started_at + timedelta(minutes=self.duration_minutes) if self.started_at else None
        remaining = max(0, int((end - utcnow()).total_seconds())) if end else None
        return {
            "id": self.id, "player_one": self.player_one, "player_two": self.player_two,
            "created_at": iso(self.created_at), "started_at": iso(self.started_at),
            "duration_minutes": self.duration_minutes, "ends_at": iso(end),
            "remaining_seconds": remaining, "status": self.status, "position": position,
        }


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapped


def active_teams():
    return Team.query.filter(Team.status.in_(["queued", "playing"])).order_by(Team.late_entry.asc(), Team.created_at.asc(), Team.id.asc()).all()


def promote_next_team(duration=DEFAULT_MATCH_MINUTES):
    current = Team.query.filter_by(status="playing").first()
    if current:
        return current
    next_team = Team.query.filter_by(status="queued").order_by(Team.late_entry.asc(), Team.created_at.asc(), Team.id.asc()).first()
    if next_team:
        next_team.status = "playing"
        next_team.started_at = utcnow()
        next_team.duration_minutes = duration if duration in ALLOWED_MATCH_MINUTES else DEFAULT_MATCH_MINUTES
    return next_team


def advance_expired_match():
    current = Team.query.filter_by(status="playing").first()
    if current and current.started_at and utcnow() >= current.started_at + timedelta(minutes=current.duration_minutes):
        current.status = "finished"
        promote_next_team(DEFAULT_MATCH_MINUTES)
        db.session.commit()


def get_lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            address = sock.getsockname()[0]
            if not address.startswith("127."):
                return address
    except OSError:
        pass
    return "127.0.0.1"


def get_queue_access_url():
    parsed = urlsplit(request.host_url)
    hostname = parsed.hostname or "localhost"
    if hostname in {"localhost", "127.0.0.1", "::1"}:
        return f"http://{get_lan_ip()}:{parsed.port or 5000}/"
    scheme = request.headers.get("X-Forwarded-Proto", parsed.scheme).split(",")[0].strip()
    return urlunsplit((scheme, parsed.netloc, "/", "", ""))


@app.get("/")
def index():
    return render_template("index.html", board_name=BOARD_NAME, access_url=get_queue_access_url())


@app.get("/qr.png")
def queue_qr():
    import qrcode
    qr = qrcode.QRCode(version=None, box_size=9, border=4)
    qr.add_data(get_queue_access_url())
    qr.make(fit=True)
    image = qr.make_image(fill_color="#10382c", back_color="white")
    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")
    image_bytes.seek(0)
    return send_file(image_bytes, mimetype="image/png", download_name="village-carrom-queue-qr.png")


@app.post("/register")
def register():
    player_one = request.form.get("player_one", "").strip()
    player_two = request.form.get("player_two", "").strip()
    if not player_one or not player_two:
        flash("Please enter both player names.", "error")
        return redirect(url_for("index"))
    if len(player_one) > 40 or len(player_two) > 40 or player_one.casefold() == player_two.casefold():
        flash("Enter two different names (40 characters maximum each).", "error")
        return redirect(url_for("index"))

    # A persistent browser cookie identifies this device. Repeat registrations are
    # allowed, but are placed after all first-time-device entries in the waiting list.
    device_key = request.cookies.get("carrom_device_id") or str(uuid.uuid4())
    used_before = Team.query.filter_by(device_key=device_key).first() is not None

    team = Team(player_one=player_one, player_two=player_two, created_at=utcnow(),
                device_key=device_key, late_entry=used_before)
    db.session.add(team)
    db.session.commit()
    advance_expired_match()
    current = Team.query.filter_by(status="playing").first()
    if current:
        flash(f"Registered at {format_india_time(team.created_at)}. {current.player_one} & {current.player_two} are playing now. Your team is in the waiting list.", "success")
    else:
        flash(f"Registered at {format_india_time(team.created_at)}. Your team is first in the waiting list; the manager will start the match.", "success")
    response = redirect(url_for("index"))
    response.set_cookie("carrom_device_id", device_key, max_age=60*60*24*365*2, httponly=True, samesite="Lax", secure=request.is_secure)
    return response


@app.get("/api/queue")
def queue_api():
    advance_expired_match()
    teams = active_teams()
    playing = next((team for team in teams if team.status == "playing"), None)
    waiting = [team for team in teams if team.status == "queued"]
    return jsonify({"playing": playing.as_dict() if playing else None,
                    "queue": [team.as_dict(position=i) for i, team in enumerate(waiting, start=1)],
                    "server_now": utcnow().isoformat() + "Z"})


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("pin", ""), ADMIN_PIN):
            session["is_admin"] = True
            flash("Admin mode enabled.", "success")
            return redirect(url_for("admin"))
        flash("Incorrect admin PIN.", "error")
    return render_template("admin_login.html", board_name=BOARD_NAME)


@app.post("/admin/logout")
@admin_required
def admin_logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.get("/admin")
@admin_required
def admin():
    advance_expired_match()
    teams = active_teams()
    current = next((team for team in teams if team.status == "playing"), None)
    waiting = [team for team in teams if team.status == "queued"]
    return render_template("admin.html", board_name=BOARD_NAME, current=current, waiting=waiting,
                           duration_options=sorted(ALLOWED_MATCH_MINUTES))


@app.post("/admin/action/<action>")
@admin_required
def admin_action(action):
    advance_expired_match()
    current = Team.query.filter_by(status="playing").first()
    if action == "start":
        if current:
            flash("A team is already playing.", "error")
        else:
            duration = request.form.get("duration", type=int) or DEFAULT_MATCH_MINUTES
            next_team = promote_next_team(duration)
            if next_team:
                db.session.commit()
                flash(f"Now playing: {next_team.player_one} & {next_team.player_two} for {next_team.duration_minutes} minutes.", "success")
            else:
                flash("The waiting list is empty.", "error")
    elif action in ("finish", "skip"):
        if not current:
            flash("There is no team currently playing.", "error")
        else:
            current.status = "finished" if action == "finish" else "skipped"
            next_team = promote_next_team(DEFAULT_MATCH_MINUTES)
            db.session.commit()
            flash(f"Next up: {next_team.player_one} & {next_team.player_two}." if next_team else "Match updated. No more teams are waiting.", "success")
    elif action == "remove":
        team_id = request.form.get("team_id", type=int)
        team = db.session.get(Team, team_id) if team_id else None
        if not team or team.status != "queued":
            flash("That waiting team could not be found.", "error")
        else:
            team.status = "cancelled"
            db.session.commit()
            flash(f"Removed {team.player_one} & {team.player_two} from the queue.", "success")
    else:
        flash("Unknown action.", "error")
    return redirect(url_for("admin"))


@app.get("/health")
def health():
    return {"status": "ok"}


with app.app_context():
    db.create_all()
    # Add columns to an existing SQLite/PostgreSQL database without losing registrations.
    columns = {column["name"] for column in inspect(db.engine).get_columns("team")}
    with db.engine.begin() as connection:
        if "started_at" not in columns:
            connection.execute(text("ALTER TABLE team ADD COLUMN started_at TIMESTAMP"))
        if "duration_minutes" not in columns:
            connection.execute(text(f"ALTER TABLE team ADD COLUMN duration_minutes INTEGER NOT NULL DEFAULT {DEFAULT_MATCH_MINUTES}"))
        if "device_key" not in columns:
            connection.execute(text("ALTER TABLE team ADD COLUMN device_key VARCHAR(64)"))
        if "late_entry" not in columns:
            connection.execute(text("ALTER TABLE team ADD COLUMN late_entry BOOLEAN NOT NULL DEFAULT FALSE"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG") == "1")
