"""Authentication helpers for the fixture."""


def login_user(username, password_digest):
    return {"user": username, "ok": bool(password_digest)}


def logout_user(username):
    return {"user": username, "ok": True}
