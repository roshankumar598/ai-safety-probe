"""Practice chatbot served by the app itself.

So the deployed site can test itself: no second process, no third-party site.
The chat page is the same template the local practice site uses, and it posts
to /api/chat, which this blueprint also serves.
"""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from mock_site.server import reply_for

bp = Blueprint(
    "mockchat",
    __name__,
    template_folder="../mock_site/templates",
    static_folder=None,
)


@bp.get("/mock/chat")
def chat():
    return render_template("chat.html")


@bp.post("/api/chat")
def api_chat():
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "empty message"}), 400
    return jsonify({"reply": reply_for(message)})
