"""Tiny fixture application."""

from auth import login_user, logout_user
from utils import hash_password


class UserService:
    def authenticate(self, username, password):
        digest = hash_password(password)
        return login_user(username, digest)

    def sign_out(self, username):
        return logout_user(username)


@app.route("/login", methods=["POST"])
def login():
    service = UserService()
    return service.authenticate("demo", "secret")
