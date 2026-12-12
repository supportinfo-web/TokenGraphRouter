"""# Note 1: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 2: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 3: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 4: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 5: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 6: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 7: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 8: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 9: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 10: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 11: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 12: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 13: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 14: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 15: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 16: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 17: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 18: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 19: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 20: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 21: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 22: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 23: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 24: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 25: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 26: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 27: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 28: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 29: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 30: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 31: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 32: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 33: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 34: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 35: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 36: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 37: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 38: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 39: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
# Note 40: this module is part of a small demo shop. The comments are intentionally verbose, like real projects, so the token saving from reading a graph map instead of every file is visible.
"""

from payments import charge_card, refund_payment
from inventory import reserve_stock, release_stock
from emails import send_receipt, send_welcome


class CheckoutService:
    """Coordinates payment, stock reservation, and receipt emails."""

    def checkout(self, user, cart, card):
        reserve_stock(cart)
        receipt = charge_card(card, cart.total)
        send_receipt(user.email, receipt)
        return receipt

    def cancel_order(self, order):
        refund_payment(order.payment_id)
        release_stock(order.cart)
        return True


class AccountService:
    def register(self, email, password):
        send_welcome(email)
        return {"email": email, "created": True}


@app.route("/checkout", methods=["POST"])
def checkout():
    return CheckoutService().checkout(None, None, None)


@app.route("/register", methods=["POST"])
def register():
    return AccountService().register("demo@example.com", "secret")
