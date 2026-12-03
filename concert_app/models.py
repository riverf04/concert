from datetime import datetime
from concert_app.extensions import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(
        db.String(32),
        nullable=False,
        default="user",
        server_default="user",
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    concert_logs = db.relationship(
        "ConcertLog",
        back_populates="user",
    )

    def __repr__(self):
        return f"<User {self.username}>"


class ConcertLog(db.Model):
    __tablename__ = "concert_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    artist = db.Column(db.String(120), nullable=False)
    venue = db.Column(db.String(120), nullable=False)
    city = db.Column(db.String(120), nullable=True)
    attended_on = db.Column(db.Date, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    user = db.relationship(
        "User",
        back_populates="concert_logs",
    )

    def __repr__(self):
        return f"<ConcertLog {self.artist} @ {self.venue}>"