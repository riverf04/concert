import math
from datetime import date, datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from concert_app.extensions import db
from concert_app.models import ConcertLog, User

api_bp = Blueprint("api", __name__)

MAX_PER_PAGE = 50


def error_response(code: str, message: str, status_code: int):
    return jsonify({"code": code, "message": message}), status_code


def serialize_user_profile(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "role": getattr(g, "user_role", "user"),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def serialize_concert_log(log: ConcertLog) -> dict:
    return {
        "id": log.id,
        "artist": log.artist,
        "venue": log.venue,
        "city": log.city,
        "attended_on": log.attended_on.isoformat() if log.attended_on else None,
        "notes": log.notes,
        "created_at": log.created_at.isoformat() if log.created_at else None,
    }


def _parse_positive_int_arg(raw_value: str, param_name: str, max_value: int | None = None):
    cleaned = raw_value.strip()
    if not cleaned:
        return None, error_response(
            "invalid_field",
            f"Query parameter '{param_name}' must be a positive integer.",
            400,
        )

    try:
        parsed = int(cleaned)
    except ValueError:
        return None, error_response(
            "invalid_field",
            f"Query parameter '{param_name}' must be a positive integer.",
            400,
        )

    if parsed < 1:
        return None, error_response(
            "invalid_field",
            f"Query parameter '{param_name}' must be at least 1.",
            400,
        )

    if max_value is not None and parsed > max_value:
        return None, error_response(
            "invalid_field",
            f"Query parameter '{param_name}' must not exceed {max_value}.",
            400,
        )

    return parsed, None


def jwt_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        parts = auth_header.split()

        if len(parts) != 2 or parts[0].lower() != "bearer":
            return error_response(
                "missing_or_invalid_token",
                "Authorization header must be formatted as: Bearer <token>.",
                401,
            )

        token = parts[1]

        try:
            payload = jwt.decode(
                token,
                current_app.config["JWT_SECRET"],
                algorithms=["HS256"],
            )
        except jwt.ExpiredSignatureError:
            return error_response(
                "token_expired",
                "Token has expired.",
                401,
            )
        except jwt.InvalidTokenError:
            return error_response(
                "invalid_token",
                "Token is invalid.",
                401,
            )

        raw_sub = payload.get("sub")
        if raw_sub is None or isinstance(raw_sub, bool):
            return error_response(
                "invalid_token",
                "Token subject is missing or invalid.",
                401,
            )

        try:
            user_id = int(raw_sub)
        except (TypeError, ValueError):
            return error_response(
                "invalid_token",
                "Token subject is invalid.",
                401,
            )

        g.jwt_payload = payload
        g.user_id = user_id
        g.user_role = payload.get("role")

        return fn(*args, **kwargs)

    return wrapper


@api_bp.route("/ping", methods=["GET"])
def ping():
    return jsonify({"status": "ok", "message": "Concert tracker API is running"})


@api_bp.route("/health", methods=["GET"])
def health_check():
    return jsonify({"status": "ok"}), 200


@api_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response(
            "invalid_request_body",
            "Request body must be a valid JSON object.",
            400,
        )

    username = data.get("username")
    password = data.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        return error_response(
            "invalid_credentials_type",
            "Both 'username' and 'password' must be strings.",
            400,
        )

    if not (3 <= len(username) <= 30):
        return error_response(
            "invalid_username_length",
            "Username must be between 3 and 30 characters.",
            400,
        )

    if not (8 <= len(password) <= 128):
        return error_response(
            "invalid_password_length",
            "Password must be between 8 and 128 characters.",
            400,
        )

    existing_user = User.query.filter_by(username=username).first()
    if existing_user is not None:
        return error_response(
            "username_taken",
            "That username is already in use.",
            409,
        )

    user = User(
        username=username,
        password_hash=generate_password_hash(password),
    )
    db.session.add(user)
    db.session.commit()

    return jsonify(
        {
            "id": user.id,
            "username": user.username,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        }
    ), 201


@api_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response(
            "invalid_request_body",
            "Request body must be a valid JSON object.",
            400,
        )

    username = data.get("username")
    password = data.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        return error_response(
            "invalid_credentials",
            "Invalid username or password.",
            401,
        )

    user = User.query.filter_by(username=username).first()
    if user is None or not check_password_hash(user.password_hash, password):
        return error_response(
            "invalid_credentials",
            "Invalid username or password.",
            401,
        )

    now = datetime.now(timezone.utc)
    expires_in = current_app.config.get("JWT_EXPIRES_SECONDS", 3600)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "exp": now + timedelta(seconds=expires_in),
    }
    token = jwt.encode(
        payload,
        current_app.config["JWT_SECRET"],
        algorithm="HS256",
    )

    return jsonify(
        {
            "access_token": token,
            "user": {
                "id": user.id,
                "username": user.username,
            },
        }
    ), 200


@api_bp.route("/protected-ping", methods=["GET"])
@jwt_required
def protected_ping():
    return jsonify(
        {
            "message": "you reached the protected route",
            "user_id": g.user_id,
        }
    ), 200


@api_bp.route("/admin-ping", methods=["GET"])
@jwt_required
def admin_ping():
    if g.user_role != "admin":
        return error_response(
            "forbidden",
            "Admin role required.",
            403,
        )

    return jsonify(
        {
            "message": "you reached the admin route",
            "user_id": g.user_id,
            "role": g.user_role,
        }
    ), 200


@api_bp.route("/profile", methods=["GET"])
@jwt_required
def get_profile():
    user = db.session.get(User, g.user_id)
    if user is None:
        return error_response(
            "user_not_found",
            "Authenticated user was not found.",
            404,
        )

    return jsonify(serialize_user_profile(user)), 200


@api_bp.route("/profile", methods=["PATCH"])
@jwt_required
def update_profile():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response(
            "invalid_request_body",
            "Request body must be a valid JSON object.",
            400,
        )

    if "username" not in data:
        return error_response(
            "missing_username",
            "Field 'username' is required.",
            400,
        )

    username = data.get("username")
    if not isinstance(username, str):
        return error_response(
            "invalid_username_type",
            "Field 'username' must be a string.",
            400,
        )

    if not (3 <= len(username) <= 30):
        return error_response(
            "invalid_username_length",
            "Username must be between 3 and 30 characters.",
            400,
        )

    user = db.session.get(User, g.user_id)
    if user is None:
        return error_response(
            "user_not_found",
            "Authenticated user was not found.",
            404,
        )

    if username != user.username:
        existing_user = User.query.filter(
            User.username == username,
            User.id != user.id,
        ).first()
        if existing_user is not None:
            return error_response(
                "username_taken",
                "That username is already in use.",
                409,
            )

        user.username = username
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return error_response(
                "username_taken",
                "That username is already in use.",
                409,
            )

    return jsonify(serialize_user_profile(user)), 200


@api_bp.route("/concert_logs", methods=["POST"])
@jwt_required
def create_concert_log():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response(
            "invalid_request_body",
            "Request body must be a valid JSON object.",
            400,
        )

    artist = data.get("artist")
    if not isinstance(artist, str) or not artist.strip():
        return error_response(
            "invalid_field",
            "Field 'artist' must be a non-empty string.",
            400,
        )

    venue = data.get("venue")
    if not isinstance(venue, str) or not venue.strip():
        return error_response(
            "invalid_field",
            "Field 'venue' must be a non-empty string.",
            400,
        )

    city = data.get("city")
    if city is not None:
        if not isinstance(city, str):
            return error_response(
                "invalid_field",
                "Field 'city' must be a string.",
                400,
            )
        city = city.strip() or None

    notes = data.get("notes")
    if notes is not None:
        if not isinstance(notes, str):
            return error_response(
                "invalid_field",
                "Field 'notes' must be a string.",
                400,
            )
        notes = notes.strip() or None

    attended_on_raw = data.get("attended_on")
    attended_on = None
    if attended_on_raw is not None:
        if not isinstance(attended_on_raw, str):
            return error_response(
                "invalid_date",
                "Field 'attended_on' must be an ISO date string (YYYY-MM-DD).",
                400,
            )
        try:
            attended_on = date.fromisoformat(attended_on_raw.strip())
        except ValueError:
            return error_response(
                "invalid_date",
                "Field 'attended_on' must be a valid ISO date (YYYY-MM-DD).",
                400,
            )

    concert_log = ConcertLog(
        user_id=g.user_id,
        artist=artist.strip(),
        venue=venue.strip(),
        city=city,
        attended_on=attended_on,
        notes=notes,
    )

    db.session.add(concert_log)
    db.session.commit()

    return jsonify(serialize_concert_log(concert_log)), 201


@api_bp.route("/concert_logs", methods=["GET"])
@jwt_required
def list_concert_logs():
    raw_page = request.args.get("page", "1")
    raw_per_page = request.args.get("per_page", "10")

    page, page_err = _parse_positive_int_arg(raw_page, "page")
    if page_err is not None:
        return page_err

    per_page, per_page_err = _parse_positive_int_arg(
        raw_per_page,
        "per_page",
        max_value=MAX_PER_PAGE,
    )
    if per_page_err is not None:
        return per_page_err

    stmt = (
        select(ConcertLog)
        .filter_by(user_id=g.user_id)
        .order_by(ConcertLog.id.asc())
    )
    pagination = db.paginate(
        stmt,
        page=page,
        per_page=per_page,
        error_out=False,
    )

    total = pagination.total
    pages = math.ceil(total / per_page) if total > 0 else 0

    return jsonify(
        {
            "items": [serialize_concert_log(log) for log in pagination.items],
            "page": page,
            "per_page": per_page,
            "total": total,
            "pages": pages,
        }
    ), 200


@api_bp.route("/concert_logs/<int:concert_log_id>", methods=["GET"])
@jwt_required
def get_concert_log(concert_log_id: int):
    log = db.session.get(ConcertLog, concert_log_id)
    if log is None or log.user_id != g.user_id:
        return error_response(
            "concert_log_not_found",
            "Concert log not found.",
            404,
        )

    return jsonify(serialize_concert_log(log)), 200


@api_bp.route("/concert_logs/<int:concert_log_id>", methods=["PATCH"])
@jwt_required
def update_concert_log(concert_log_id: int):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response(
            "invalid_request_body",
            "Request body must be a valid JSON object.",
            400,
        )

    updates = {}

    if "artist" in data:
        artist = data.get("artist")
        if not isinstance(artist, str) or not artist.strip():
            return error_response(
                "invalid_field",
                "Field 'artist' must be a non-empty string.",
                400,
            )
        updates["artist"] = artist.strip()

    if "venue" in data:
        venue = data.get("venue")
        if not isinstance(venue, str) or not venue.strip():
            return error_response(
                "invalid_field",
                "Field 'venue' must be a non-empty string.",
                400,
            )
        updates["venue"] = venue.strip()

    if "city" in data:
        city = data.get("city")
        if city is not None and not isinstance(city, str):
            return error_response(
                "invalid_field",
                "Field 'city' must be a string.",
                400,
            )
        updates["city"] = city.strip() or None if isinstance(city, str) else None

    if "notes" in data:
        notes = data.get("notes")
        if notes is not None and not isinstance(notes, str):
            return error_response(
                "invalid_field",
                "Field 'notes' must be a string.",
                400,
            )
        updates["notes"] = notes.strip() or None if isinstance(notes, str) else None

    if "attended_on" in data:
        attended_on_raw = data.get("attended_on")
        if attended_on_raw is None:
            updates["attended_on"] = None
        elif not isinstance(attended_on_raw, str):
            return error_response(
                "invalid_date",
                "Field 'attended_on' must be an ISO date string (YYYY-MM-DD).",
                400,
            )
        else:
            try:
                updates["attended_on"] = date.fromisoformat(attended_on_raw.strip())
            except ValueError:
                return error_response(
                    "invalid_date",
                    "Field 'attended_on' must be a valid ISO date (YYYY-MM-DD).",
                    400,
                )

    log = db.session.get(ConcertLog, concert_log_id)
    if log is None:
        return error_response(
            "concert_log_not_found",
            "Concert log not found.",
            404,
        )

    if log.user_id != g.user_id:
        return error_response(
            "forbidden",
            "You do not have access to this concert log.",
            403,
        )

    for field, value in updates.items():
        setattr(log, field, value)

    db.session.commit()
    return jsonify(serialize_concert_log(log)), 200


@api_bp.route("/concert_logs/<int:concert_log_id>", methods=["DELETE"])
@jwt_required
def delete_concert_log(concert_log_id: int):
    log = db.session.get(ConcertLog, concert_log_id)
    if log is None or log.user_id != g.user_id:
        return error_response(
            "concert_log_not_found",
            "Concert log not found.",
            404,
        )

    db.session.delete(log)
    db.session.commit()
    return jsonify({"deleted": True, "id": concert_log_id}), 200