from flask import Flask, render_template, request, jsonify, redirect, url_for, send_from_directory
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_bcrypt import Bcrypt
from datetime import datetime, timedelta
import os

from models import db, User, StudySession, CognitiveAssessment, ChatMessage
from utils import speech_to_text, get_ai_response, calculate_cognitive_load, get_remaining_requests

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///cognitive_load.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


with app.app_context():
    db.create_all()


# ==================== PAGE ROUTES ====================

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()

        if user and bcrypt.check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        return render_template('login.html', error='Invalid credentials')

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')

        if User.query.filter_by(username=username).first():
            return render_template('register.html', error='Username exists')
        if User.query.filter_by(email=email).first():
            return render_template('register.html', error='Email exists')

        password_hash = bcrypt.generate_password_hash(password).decode('utf-8')
        user = User(username=username, email=email, password_hash=password_hash)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        return redirect(url_for('dashboard'))

    return render_template('register.html')


@app.route('/dashboard')
@login_required
def dashboard():
    recent_sessions = StudySession.query.filter_by(user_id=current_user.id) \
        .order_by(StudySession.completed_at.desc()).limit(5).all()

    assessments = CognitiveAssessment.query.filter_by(user_id=current_user.id) \
        .order_by(CognitiveAssessment.created_at.desc()).limit(10).all()

    total_sessions = StudySession.query.filter_by(user_id=current_user.id).count()
    avg_focus = db.session.query(db.func.avg(StudySession.focus_score)) \
                    .filter_by(user_id=current_user.id).scalar() or 0

    avg_cognitive_load = db.session.query(db.func.avg(CognitiveAssessment.cognitive_load_score)) \
                             .filter_by(user_id=current_user.id).scalar() or 0

    return render_template('dashboard_new.html',
                           recent_sessions=recent_sessions,
                           assessments=assessments,
                           total_sessions=total_sessions,
                           avg_focus=round(avg_focus, 1),
                           avg_cognitive_load=round(avg_cognitive_load, 1))


@app.route('/study-timer')
@login_required
def study_timer():
    return render_template('study_timer.html')


@app.route('/voice-chatbot')
@login_required
def voice_chatbot():
    return render_template('voice_chatbot.html')


@app.route('/report')
@login_required
def report():
    return render_template('report.html')


@app.route('/about')
@login_required
def about():
    return render_template('about.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))


# ==================== API ROUTES ====================

@app.route('/api/save-study-session', methods=['POST'])
@login_required
def save_study_session():
    data = request.json
    session = StudySession(
        user_id=current_user.id,
        duration_minutes=data.get('duration', 0),
        subject=data.get('subject', 'General'),
        focus_score=data.get('focus_score', 0)
    )
    db.session.add(session)
    db.session.commit()
    return jsonify({'success': True})


@app.route('/api/voice-input', methods=['POST'])
@login_required
def voice_input():
    text = speech_to_text()
    return jsonify({'text': text})


@app.route('/api/chat', methods=['POST'])
@login_required
def chat():
    data = request.json
    user_message = data.get('message', '')
    ai_response = get_ai_response(user_message)

    chat_msg = ChatMessage(
        user_id=current_user.id,
        message=user_message,
        response=ai_response
    )
    db.session.add(chat_msg)
    db.session.commit()

    return jsonify({'response': ai_response})


@app.route('/api/assess-cognitive-load', methods=['POST'])
@login_required
def assess_cognitive_load():
    data = request.json
    mental_effort = int(data.get('mental_effort', 5))
    frustration = int(data.get('frustration', 5))
    performance = float(data.get('performance', 70))

    cognitive_load = calculate_cognitive_load(mental_effort, frustration, performance)

    assessment = CognitiveAssessment(
        user_id=current_user.id,
        cognitive_load_score=cognitive_load,
        mental_effort=mental_effort,
        frustration_level=frustration,
        performance_score=performance,
        notes=data.get('notes', '')
    )
    db.session.add(assessment)
    db.session.commit()

    return jsonify({'cognitive_load': cognitive_load})


@app.route('/api/generate-report', methods=['POST'])
@login_required
def generate_report():
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib import colors

        data = request.json
        report_type = data.get('type', 'weekly')

        if report_type == 'daily':
            start_date = datetime.utcnow() - timedelta(days=1)
            title = "Daily Report"
        elif report_type == 'weekly':
            start_date = datetime.utcnow() - timedelta(days=7)
            title = "Weekly Report"
        else:
            start_date = datetime.utcnow() - timedelta(days=30)
            title = "Monthly Report"

        study_sessions = StudySession.query.filter(
            StudySession.user_id == current_user.id,
            StudySession.completed_at >= start_date
        ).all()

        assessments = CognitiveAssessment.query.filter(
            CognitiveAssessment.user_id == current_user.id,
            CognitiveAssessment.created_at >= start_date
        ).all()

        if not os.path.exists('reports'):
            os.makedirs('reports')

        filename_only = f"{current_user.username}_{report_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        filename = os.path.join('reports', filename_only)

        doc = SimpleDocTemplate(filename, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []

        title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], fontSize=24,
                                     textColor=colors.HexColor('#1a1a2e'))
        story.append(Paragraph(f"Cognitive Load Analysis - {title}", title_style))
        story.append(Spacer(1, 12))

        story.append(Paragraph(f"User: {current_user.username}", styles['Normal']))
        story.append(Paragraph(f"Email: {current_user.email}", styles['Normal']))
        story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
        story.append(Spacer(1, 20))

        total_study_time = sum(s.duration_minutes for s in study_sessions)
        avg_focus = sum(s.focus_score for s in study_sessions) / len(study_sessions) if study_sessions else 0
        avg_cognitive_load = sum(a.cognitive_load_score for a in assessments) / len(assessments) if assessments else 0

        summary_data = [
            ['Metric', 'Value'],
            ['Total Study Time', f"{total_study_time} minutes"],
            ['Average Focus', f"{avg_focus:.1f}/10"],
            ['Average Cognitive Load', f"{avg_cognitive_load:.1f}%"],
            ['Study Sessions', str(len(study_sessions))]
        ]

        table = Table(summary_data, colWidths=[200, 200])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (1, 0), colors.HexColor('#16213e')),
            ('TEXTCOLOR', (0, 0), (1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        story.append(table)

        doc.build(story)

        return jsonify({'success': True, 'report_url': filename_only})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/download/<filename>')
@login_required
def download_file(filename):
    return send_from_directory('reports', filename, as_attachment=True)


if __name__ == '__main__':
    app.run(debug=True)