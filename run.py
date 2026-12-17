import sys
import os
import subprocess
import threading
import time
import webbrowser
from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify
from analyzer import analyze_ticker, InvalidTickerError


def get_resource_path(relative_path):
    """Absolute path to a bundled resource (works in dev and PyInstaller)."""
    if getattr(sys, 'frozen', False):
        base_path = sys._MEIPASS
    else:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


def get_app_dir():
    """Directory where the exe (or run.py) actually lives — for .env lookup."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def bootstrap_environment():
    if getattr(sys, 'frozen', False):
        return  # exe already has everything bundled

    project_dir = os.path.dirname(os.path.abspath(__file__))
    venv_dir = os.path.join(project_dir, '.venv')
    req_file = os.path.join(project_dir, 'requirements.txt')
    marker = os.path.join(venv_dir, '.installed')

    if os.name == 'nt':
        venv_python = os.path.join(venv_dir, 'Scripts', 'python.exe')
        pip_exe = os.path.join(venv_dir, 'Scripts', 'pip.exe')
    else:
        venv_python = os.path.join(venv_dir, 'bin', 'python')
        pip_exe = os.path.join(venv_dir, 'bin', 'pip')

    if sys.executable == venv_python:
        return

    if not os.path.exists(venv_dir):
        subprocess.run([sys.executable, '-m', 'venv', venv_dir])

    if not os.path.exists(req_file):
        print("ERROR: requirements.txt missing!")
        sys.exit(1)

    if not os.path.exists(marker):
        subprocess.run([pip_exe, 'install', '-r', req_file])
        open(marker, 'w').close()

    print("\nSetup complete! Launching application...\n")
    subprocess.run([venv_python] + sys.argv)
    sys.exit()


if __name__ == '__main__':
    bootstrap_environment()


load_dotenv(dotenv_path=os.path.join(get_app_dir(), '.env'))


app = Flask(
    __name__,
    template_folder=get_resource_path('templates'),
    static_folder=get_resource_path('static'),
)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    ticker = request.form.get("ticker", "").strip().upper()
    try:
        result = analyze_ticker(ticker)
        return render_template("result.html", result=result)
    except InvalidTickerError as e:
        return render_template("index.html", error=str(e), ticker=ticker)
    except Exception as e:
        return render_template("index.html", error=f"Could not analyze '{ticker}'. {e}", ticker=ticker)


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/api/analyze/<ticker>")
def api_analyze(ticker):
    try:
        return jsonify(analyze_ticker(ticker.upper()))
    except InvalidTickerError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/learn")
def learn():
    return render_template("learn.html")


@app.route("/disclaimer")
def disclaimer():
    return render_template("disclaimer.html")


if __name__ == "__main__":
    def open_browser():
        time.sleep(1.5)
        webbrowser.open('http://127.0.0.1:5000')

    threading.Thread(target=open_browser, daemon=True).start()
    app.run(debug=False, host='127.0.0.1', port=5000)