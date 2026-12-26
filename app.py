"""
Holly — your tacky little personal agent.
A Flask web service that runs on a Fly.io Sprite and uses the Box Sprites
connector for memory. Bind 0.0.0.0:8080 (Sprites' internal_port).
"""
import os
import time

from flask import Flask, request, jsonify, render_template

from agent import Holly

app = Flask(__name__)
holly = Holly()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health")
def health():
    return "ok", 200


@app.route("/api/status")
def status():
    return jsonify({
        "box": {"live": holly.memory.live, "backend": holly.memory.backend},
        "llm": {"live": holly.llm.live},
        "sprite_url": os.environ.get("SPRITE_PUBLIC_URL", ""),
    })


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    msg = (data.get("message") or "").strip()
    history = data.get("history", [])
    if not msg:
        return jsonify({"reply": "Say something festive! 🎄"}), 400
    try:
        out = holly.respond(msg, history)
    except Exception as e:  # noqa: BLE001
        return jsonify({"reply": f"🧯 A snowflake crashed into the server: {e}"}), 500
    return jsonify(out)


@app.route("/api/notes", methods=["GET", "POST"])
def notes():
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        title = d.get("title") or f"note-{int(time.time())}"
        content = d.get("content", "")
        res = holly.memory.save_note(title, content)
        return jsonify({"saved": res, "notes": holly.memory.list_notes()})
    return jsonify({"notes": holly.memory.list_notes()})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
