from flask import Flask, render_template, request, redirect, url_for, send_from_directory, Response, session
import cv2
import pytesseract
import os
import csv
import sqlite3
from datetime import datetime
from werkzeug.utils import secure_filename

# Configure Tesseract OCR path
pytesseract.pytesseract.tesseract_cmd = r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe"

# Folder configuration
UPLOAD_FOLDER = 'assets_folder/uploads_new'
CROPPED_FOLDER = 'assets_folder/cropped_new'
CSV_PATH = 'results.csv'
DB_PATH = 'numberplates.db'
USERS_FILE = 'users_new.csv'

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['CROPPED_FOLDER'] = CROPPED_FOLDER
app.secret_key = 'secureloginkey'

# Ensure folders exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(CROPPED_FOLDER, exist_ok=True)

# Initialize CSV for results
if not os.path.exists(CSV_PATH):
    with open(CSV_PATH, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Timestamp', 'Filename', 'Extracted Number'])

# Initialize database
conn = sqlite3.connect(DB_PATH)
c = conn.cursor()
c.execute('''CREATE TABLE IF NOT EXISTS plates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT,
    filename TEXT,
    number TEXT)''')
conn.commit()
conn.close()

# User management
def load_users_new():
    users = {}
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'r') as f:
            reader = csv.reader(f)
            for row in reader:
                if len(row) == 2:
                    users[row[0]] = row[1]
    return users

def save_user_new(username, password):
    with open(USERS_FILE, 'a', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([username, password])

# Number plate detection
def detect_number_plate(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.bilateralFilter(gray, 11, 17, 17)
    edged = cv2.Canny(blurred, 30, 200)

    contours, _ = cv2.findContours(edged.copy(), cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)

    for cnt in contours:
        approx = cv2.approxPolyDP(cnt, 0.03 * cv2.arcLength(cnt, True), True)
        if len(approx) == 4:
            x, y, w, h = cv2.boundingRect(cnt)
            roi = image[y:y+h, x:x+w]
            text = pytesseract.image_to_string(roi, config='--psm 8')
            return roi, text.strip()
    return None, "Plate not found"

# Save data to CSV and DB
def save_data(image, text):
    timestamp = datetime.now().strftime('%Y-%m-%d %H-%M-%S')
    filename = f"webcam_{timestamp}.jpg"
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    cv2.imwrite(filepath, image)

    with open(CSV_PATH, 'a', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([timestamp, filename, text])

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO plates (timestamp, filename, number) VALUES (?, ?, ?)",
              (timestamp, filename, text))
    conn.commit()
    conn.close()

# Combined login and signup
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        form_type = request.form.get('form_type')

        if form_type == 'login':
            username = request.form['username']
            password = request.form['password']
            users = load_users_new()
            if username in users and users[username] == password:
                session['logged_in'] = True
                return redirect(url_for('index'))
            else:
                return render_template('login_new.html', error="Invalid login credentials")

        elif form_type == 'signup':
            new_username = request.form['new_username']
            new_password = request.form['new_password']
            users = load_users_new()
            if new_username in users:
                return render_template('login_new.html', error="Username already exists")
            save_user_new(new_username, new_password)
            return render_template('login_new.html', error="Account created successfully! Please login.")

    return render_template('login_new.html')

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('login'))

@app.route('/', methods=['GET', 'POST'])
def index():
    if 'logged_in' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':
        if 'image' not in request.files:
            return redirect(request.url)

        file = request.files['image']
        if file.filename == '':
            return redirect(request.url)

        if file:
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)

            image = cv2.imread(filepath)
            roi, extracted_number = detect_number_plate(image)
            cropped_filename = None

            if roi is not None:
                cropped_filename = filename.split('.')[0] + '_cropped.jpg'
                cropped_path = os.path.join(CROPPED_FOLDER, cropped_filename)
                cv2.imwrite(cropped_path, roi)

            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            with open(CSV_PATH, 'a', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([timestamp, filename, extracted_number])

            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("INSERT INTO plates (timestamp, filename, number) VALUES (?, ?, ?)",
                      (timestamp, filename, extracted_number))
            conn.commit()
            conn.close()

            return render_template('index_new.html', filename=filename, cropped_filename=cropped_filename, number=extracted_number)

    return render_template('index_new.html', filename=None, cropped_filename=None, number=None)

@app.route('/uploads_new/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/cropped_new/<filename>')
def cropped_file(filename):
    return send_from_directory(app.config['CROPPED_FOLDER'], filename)

@app.route('/webcam')
def webcam():
    if 'logged_in' not in session:
        return redirect(url_for('login'))
    return render_template('webcam_new.html')

def gen_frames():
    cap = cv2.VideoCapture(0)
    while True:
        success, frame = cap.read()
        if not success:
            break

        roi, text = detect_number_plate(frame)
        if roi is not None and text and text != "Plate not found":
            save_data(roi, text)
            cv2.rectangle(frame, (10, 10), (350, 60), (0, 0, 0), -1)
            cv2.putText(frame, f"Detected: {text}", (15, 45), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

        ret, buffer = cv2.imencode('.jpg', frame)
        frame = buffer.tobytes()
        yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')

@app.route('/video_feed')
def video_feed():
    if 'logged_in' not in session:
        return redirect(url_for('login'))
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/dashboard')
def dashboard():
    if 'logged_in' not in session:
        return redirect(url_for('login'))

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT timestamp, filename, number FROM plates ORDER BY id DESC")
    records = c.fetchall()
    conn.close()
    return render_template('dashboard_new.html', records=records)

if __name__ == '__main__':
    app.run(debug=True)
