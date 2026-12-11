from flask import Flask, render_template, request, jsonify
import random

app = Flask(__name__)
app.secret_key = "secret123"

results = []

texts = [
    "The quick brown fox jumps over the lazy dog",
    "Typing is a very important skill for students",
    "Practice makes perfect so keep typing every day",
]


@app.route("/")
def index():
    text = random.choice(texts)
    return render_template("index.html", text=text, results=results)


@app.route("/submit", methods=["POST"])
def submit():
    data = request.get_json()
    results.append({"wpm": data["wpm"], "accuracy": data["accuracy"], "name": data["name"]})
    return jsonify({"status": "success"})


@app.route("/leaderboard")
def leaderboard():
    sorted_results = sorted(results, key=lambda x: x["wpm"], reverse=True)
    return jsonify(sorted_results)


if __name__ == "__main__":
    app.run(debug=True)
