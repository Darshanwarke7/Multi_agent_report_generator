import os
import json
import markdown2
from flask import Flask, render_template, request, jsonify, Response, send_file
from dotenv import load_dotenv

from agents import run_pipeline, AgentError
import db

load_dotenv()

app = Flask(__name__)
db.init_db()


@app.route("/")
def index():
    history = db.get_all_reports()
    return render_template("index.html", history=history)


@app.route("/generate", methods=["POST"])
def generate():
    topic = request.form.get("topic", "").strip()
    if not topic:
        return jsonify({"error": "Please enter a topic."}), 400

    try:
        result = run_pipeline(topic)
    except AgentError as e:
        return jsonify({"error": str(e)}), 500
    except Exception as e:
        return jsonify({"error": f"Unexpected error: {e}"}), 500

    report_id = db.save_report(result)
    result["report_id"] = report_id
    result["report_html"] = markdown2.markdown(result["report_markdown"], extras=["fenced-code-blocks", "tables"])
    return jsonify(result)


@app.route("/report/<int:report_id>")
def view_report(report_id):
    row = db.get_report(report_id)
    if not row:
        return "Report not found", 404
    html = markdown2.markdown(row["report_markdown"], extras=["fenced-code-blocks", "tables"])
    return render_template("report.html", report=row, report_html=html)


@app.route("/report/<int:report_id>/download")
def download_report(report_id):
    row = db.get_report(report_id)
    if not row:
        return "Report not found", 404
    filename = f"reports/report_{report_id}.md"
    os.makedirs("reports", exist_ok=True)
    with open(filename, "w", encoding="utf-8") as f:
        f.write(row["report_markdown"])
    return send_file(filename, as_attachment=True)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
