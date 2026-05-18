import sys
import os

# 1. FIX THE PATH ERROR FOR ai_pipeline
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.append(CURRENT_DIR)

# 2. YOUR WORKING FLASK & BROWSER CODE
from flask import Flask, render_template, jsonify, request
from werkzeug.utils import secure_filename
import webbrowser
import threading
import time
import ai_pipeline 

# Because 'templates' and 'static' are in the same folder as this script,
# Flask finds them automatically. We don't need custom paths!
app = Flask(__name__)
STORAGE_DIR = os.path.join(os.path.dirname(CURRENT_DIR), 'Storage')
ALLOWED_EXTENSIONS = {'.pdf'}


def list_pdf_files():
    if not os.path.exists(STORAGE_DIR):
        os.makedirs(STORAGE_DIR)
    return sorted(
        filename for filename in os.listdir(STORAGE_DIR)
        if os.path.splitext(filename)[1].lower() in ALLOWED_EXTENSIONS
    )


@app.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

@app.route('/')
def home():
    return render_template('index.html', files=list_pdf_files())

@app.route('/files')
def files():
    return jsonify({"status": "success", "files": list_pdf_files()})

@app.route('/upload', methods=['POST'])
def upload_pdf():
    uploaded = request.files.get('pdf')
    if not uploaded or uploaded.filename == '':
        return jsonify({"status": "error", "message": "Please choose a PDF file."}), 400

    filename = secure_filename(uploaded.filename)
    extension = os.path.splitext(filename)[1].lower()
    if extension not in ALLOWED_EXTENSIONS:
        return jsonify({"status": "error", "message": "Only PDF files are supported."}), 400

    os.makedirs(STORAGE_DIR, exist_ok=True)
    uploaded.save(os.path.join(STORAGE_DIR, filename))
    return jsonify({"status": "success", "filename": filename, "files": list_pdf_files()})

@app.route('/extract/<filename>')
def extract_text(filename):
    try:
        result = ai_pipeline.extract_pdf_details(filename)
        return jsonify({"status": "success", **result})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})

def open_browser():
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:5000")

if __name__ == "__main__":
    threading.Thread(target=open_browser, daemon=True).start()
    app.run(host='127.0.0.1', port=5000, debug=False)
