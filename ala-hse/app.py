from flask import Flask, render_template, request, jsonify, session, redirect, url_for, send_from_directory
from flask_socketio import SocketIO, emit, join_room
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, date, timedelta
from functools import wraps
import os, json

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'ala-hse-secret-2024')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///ala_hse.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

db = SQLAlchemy(app)
socketio = SocketIO(app, cors_allowed_origins="*")

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'doc', 'docx', 'xls', 'xlsx'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# ─── MODELS ───────────────────────────────────────────────────────────────────

class Utente(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    nome = db.Column(db.String(100))
    cognome = db.Column(db.String(100))
    email = db.Column(db.String(120))
    ruolo = db.Column(db.String(20), default='operatore')  # admin, rqhse, operatore
    attivo = db.Column(db.Boolean, default=True)
    creato_il = db.Column(db.DateTime, default=datetime.utcnow)

class Dipendente(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    matricola = db.Column(db.String(20), unique=True)
    nome = db.Column(db.String(100), nullable=False)
    cognome = db.Column(db.String(100), nullable=False)
    data_nascita = db.Column(db.Date)
    codice_fiscale = db.Column(db.String(16))
    mansione = db.Column(db.String(100))
    reparto = db.Column(db.String(100))
    data_assunzione = db.Column(db.Date)
    telefono = db.Column(db.String(20))
    email = db.Column(db.String(120))
    attivo = db.Column(db.Boolean, default=True)
    note = db.Column(db.Text)

class Formazione(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    dipendente_id = db.Column(db.Integer, db.ForeignKey('dipendente.id'), nullable=False)
    dipendente = db.relationship('Dipendente', backref='formazioni')
    corso = db.Column(db.String(200), nullable=False)
    tipologia = db.Column(db.String(100))
    data_corso = db.Column(db.Date)
    data_scadenza = db.Column(db.Date)
    ore = db.Column(db.Float)
    ente_formatore = db.Column(db.String(200))
    superato = db.Column(db.Boolean, default=True)
    allegato = db.Column(db.String(300))
    note = db.Column(db.Text)

class DPI(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(200), nullable=False)
    categoria = db.Column(db.String(100))
    marca = db.Column(db.String(100))
    modello = db.Column(db.String(100))
    taglia = db.Column(db.String(20))
    data_consegna = db.Column(db.Date)
    data_scadenza = db.Column(db.Date)
    dipendente_id = db.Column(db.Integer, db.ForeignKey('dipendente.id'))
    dipendente = db.relationship('Dipendente', backref='dpi_assegnati')
    quantita = db.Column(db.Integer, default=1)
    firmato = db.Column(db.Boolean, default=False)
    allegato = db.Column(db.String(300))
    note = db.Column(db.Text)

class Macchinario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(200), nullable=False)
    matricola = db.Column(db.String(100))
    marca = db.Column(db.String(100))
    modello = db.Column(db.String(100))
    anno = db.Column(db.Integer)
    reparto = db.Column(db.String(100))
    ubicazione = db.Column(db.String(200))
    data_acquisto = db.Column(db.Date)
    attivo = db.Column(db.Boolean, default=True)
    note = db.Column(db.Text)

class Manutenzione(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    macchinario_id = db.Column(db.Integer, db.ForeignKey('macchinario.id'), nullable=False)
    macchinario = db.relationship('Macchinario', backref='manutenzioni')
    tipo = db.Column(db.String(50))  # preventiva, correttiva, straordinaria
    descrizione = db.Column(db.Text)
    data_esecuzione = db.Column(db.Date)
    data_prossima = db.Column(db.Date)
    esecutore = db.Column(db.String(200))
    costo = db.Column(db.Float)
    completata = db.Column(db.Boolean, default=False)
    allegato = db.Column(db.String(300))
    note = db.Column(db.Text)

class VisitaMedica(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    dipendente_id = db.Column(db.Integer, db.ForeignKey('dipendente.id'), nullable=False)
    dipendente = db.relationship('Dipendente', backref='visite')
    tipo_visita = db.Column(db.String(100))
    data_visita = db.Column(db.Date)
    data_scadenza = db.Column(db.Date)
    medico = db.Column(db.String(200))
    giudizio = db.Column(db.String(100))  # idoneo, idoneo con prescrizioni, non idoneo
    allegato = db.Column(db.String(300))
    note = db.Column(db.Text)

class Segnalazione(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tipo = db.Column(db.String(50))  # nc, segnalazione, audit, controllo
    titolo = db.Column(db.String(200), nullable=False)
    descrizione = db.Column(db.Text)
    reparto = db.Column(db.String(100))
    data_apertura = db.Column(db.Date, default=date.today)
    data_chiusura = db.Column(db.Date)
    gravita = db.Column(db.String(20))  # bassa, media, alta, critica
    stato = db.Column(db.String(20), default='aperta')  # aperta, in_corso, chiusa
    responsabile = db.Column(db.String(200))
    azione_correttiva = db.Column(db.Text)
    allegato = db.Column(db.String(300))
    creato_da = db.Column(db.Integer, db.ForeignKey('utente.id'))
    note = db.Column(db.Text)

class Messaggio(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    mittente_id = db.Column(db.Integer, db.ForeignKey('utente.id'), nullable=False)
    mittente = db.relationship('Utente', foreign_keys=[mittente_id])
    destinatario_id = db.Column(db.Integer, db.ForeignKey('utente.id'))
    destinatario = db.relationship('Utente', foreign_keys=[destinatario_id])
    room = db.Column(db.String(50), default='generale')
    testo = db.Column(db.Text)
    allegato = db.Column(db.String(300))
    allegato_nome = db.Column(db.String(200))
    letto = db.Column(db.Boolean, default=False)
    inviato_il = db.Column(db.DateTime, default=datetime.utcnow)

# ─── AUTH ─────────────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        u = Utente.query.get(session['user_id'])
        if u.ruolo not in ['admin', 'rqhse']:
            return jsonify({'error': 'Non autorizzato'}), 403
        return f(*args, **kwargs)
    return decorated

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.get_json()
        u = Utente.query.filter_by(username=data['username']).first()
        if u and check_password_hash(u.password_hash, data['password']) and u.attivo:
            session['user_id'] = u.id
            session['username'] = u.username
            session['ruolo'] = u.ruolo
            session['nome'] = f"{u.nome} {u.cognome}"
            return jsonify({'ok': True, 'ruolo': u.ruolo})
        return jsonify({'ok': False, 'msg': 'Credenziali non valide'}), 401
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    return render_template('index.html', user=session)

# ─── API DIPENDENTI ───────────────────────────────────────────────────────────

@app.route('/api/dipendenti', methods=['GET', 'POST'])
@login_required
def api_dipendenti():
    if request.method == 'GET':
        dips = Dipendente.query.filter_by(attivo=True).order_by(Dipendente.cognome).all()
        return jsonify([{
            'id': d.id, 'matricola': d.matricola, 'nome': d.nome, 'cognome': d.cognome,
            'mansione': d.mansione, 'reparto': d.reparto,
            'data_assunzione': str(d.data_assunzione) if d.data_assunzione else None,
            'email': d.email, 'telefono': d.telefono
        } for d in dips])
    data = request.get_json()
    d = Dipendente(**{k: v for k, v in data.items() if k in Dipendente.__table__.columns.keys()})
    if data.get('data_nascita'): d.data_nascita = datetime.strptime(data['data_nascita'], '%Y-%m-%d').date()
    if data.get('data_assunzione'): d.data_assunzione = datetime.strptime(data['data_assunzione'], '%Y-%m-%d').date()
    db.session.add(d)
    db.session.commit()
    return jsonify({'id': d.id, 'ok': True})

@app.route('/api/dipendenti/<int:did>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def api_dipendente(did):
    d = Dipendente.query.get_or_404(did)
    if request.method == 'GET':
        return jsonify({c.name: str(getattr(d, c.name)) for c in d.__table__.columns})
    if request.method == 'PUT':
        data = request.get_json()
        for k, v in data.items():
            if hasattr(d, k) and k not in ['id']:
                if k in ['data_nascita', 'data_assunzione'] and v:
                    setattr(d, k, datetime.strptime(v, '%Y-%m-%d').date())
                else:
                    setattr(d, k, v)
        db.session.commit()
        return jsonify({'ok': True})
    d.attivo = False
    db.session.commit()
    return jsonify({'ok': True})

# ─── API FORMAZIONE ───────────────────────────────────────────────────────────

@app.route('/api/formazione', methods=['GET', 'POST'])
@login_required
def api_formazione():
    if request.method == 'GET':
        items = Formazione.query.join(Dipendente).order_by(Formazione.data_scadenza).all()
        today = date.today()
        result = []
        for f in items:
            scad = f.data_scadenza
            stato = 'ok'
            if scad:
                diff = (scad - today).days
                if diff < 0: stato = 'scaduta'
                elif diff <= 30: stato = 'in_scadenza'
            result.append({
                'id': f.id, 'dipendente_id': f.dipendente_id,
                'dipendente': f"{f.dipendente.cognome} {f.dipendente.nome}",
                'corso': f.corso, 'tipologia': f.tipologia,
                'data_corso': str(f.data_corso) if f.data_corso else None,
                'data_scadenza': str(f.data_scadenza) if f.data_scadenza else None,
                'ore': f.ore, 'ente_formatore': f.ente_formatore,
                'superato': f.superato, 'stato': stato
            })
        return jsonify(result)
    data = request.get_json()
    f = Formazione(
        dipendente_id=data['dipendente_id'], corso=data['corso'],
        tipologia=data.get('tipologia'), ore=data.get('ore'),
        ente_formatore=data.get('ente_formatore'),
        superato=data.get('superato', True), note=data.get('note')
    )
    if data.get('data_corso'): f.data_corso = datetime.strptime(data['data_corso'], '%Y-%m-%d').date()
    if data.get('data_scadenza'): f.data_scadenza = datetime.strptime(data['data_scadenza'], '%Y-%m-%d').date()
    db.session.add(f)
    db.session.commit()
    return jsonify({'id': f.id, 'ok': True})

@app.route('/api/formazione/<int:fid>', methods=['PUT', 'DELETE'])
@login_required
def api_formazione_item(fid):
    f = Formazione.query.get_or_404(fid)
    if request.method == 'DELETE':
        db.session.delete(f)
        db.session.commit()
        return jsonify({'ok': True})
    data = request.get_json()
    for k, v in data.items():
        if hasattr(f, k) and k not in ['id']:
            if k in ['data_corso', 'data_scadenza'] and v:
                setattr(f, k, datetime.strptime(v, '%Y-%m-%d').date())
            else:
                setattr(f, k, v)
    db.session.commit()
    return jsonify({'ok': True})

# ─── API DPI ─────────────────────────────────────────────────────────────────

@app.route('/api/dpi', methods=['GET', 'POST'])
@login_required
def api_dpi():
    if request.method == 'GET':
        items = DPI.query.order_by(DPI.data_consegna.desc()).all()
        today = date.today()
        result = []
        for d in items:
            stato = 'ok'
            if d.data_scadenza:
                diff = (d.data_scadenza - today).days
                if diff < 0: stato = 'scaduto'
                elif diff <= 30: stato = 'in_scadenza'
            result.append({
                'id': d.id, 'nome': d.nome, 'categoria': d.categoria,
                'marca': d.marca, 'modello': d.modello, 'taglia': d.taglia,
                'data_consegna': str(d.data_consegna) if d.data_consegna else None,
                'data_scadenza': str(d.data_scadenza) if d.data_scadenza else None,
                'dipendente_id': d.dipendente_id,
                'dipendente': f"{d.dipendente.cognome} {d.dipendente.nome}" if d.dipendente else None,
                'firmato': d.firmato, 'quantita': d.quantita, 'stato': stato
            })
        return jsonify(result)
    data = request.get_json()
    d = DPI(
        nome=data['nome'], categoria=data.get('categoria'), marca=data.get('marca'),
        modello=data.get('modello'), taglia=data.get('taglia'),
        dipendente_id=data.get('dipendente_id'), quantita=data.get('quantita', 1),
        firmato=data.get('firmato', False), note=data.get('note')
    )
    if data.get('data_consegna'): d.data_consegna = datetime.strptime(data['data_consegna'], '%Y-%m-%d').date()
    if data.get('data_scadenza'): d.data_scadenza = datetime.strptime(data['data_scadenza'], '%Y-%m-%d').date()
    db.session.add(d)
    db.session.commit()
    return jsonify({'id': d.id, 'ok': True})

@app.route('/api/dpi/<int:did>', methods=['PUT', 'DELETE'])
@login_required
def api_dpi_item(did):
    d = DPI.query.get_or_404(did)
    if request.method == 'DELETE':
        db.session.delete(d)
        db.session.commit()
        return jsonify({'ok': True})
    data = request.get_json()
    for k, v in data.items():
        if hasattr(d, k) and k not in ['id']:
            if k in ['data_consegna', 'data_scadenza'] and v:
                setattr(d, k, datetime.strptime(v, '%Y-%m-%d').date())
            else:
                setattr(d, k, v)
    db.session.commit()
    return jsonify({'ok': True})

# ─── API MACCHINARI ───────────────────────────────────────────────────────────

@app.route('/api/macchinari', methods=['GET', 'POST'])
@login_required
def api_macchinari():
    if request.method == 'GET':
        items = Macchinario.query.filter_by(attivo=True).order_by(Macchinario.nome).all()
        today = date.today()
        result = []
        for m in items:
            prossima = Manutenzione.query.filter_by(macchinario_id=m.id, completata=False)\
                .order_by(Manutenzione.data_prossima).first()
            stato_man = 'ok'
            if prossima and prossima.data_prossima:
                diff = (prossima.data_prossima - today).days
                if diff < 0: stato_man = 'scaduta'
                elif diff <= 14: stato_man = 'in_scadenza'
            result.append({
                'id': m.id, 'nome': m.nome, 'matricola': m.matricola,
                'marca': m.marca, 'modello': m.modello, 'reparto': m.reparto,
                'ubicazione': m.ubicazione, 'anno': m.anno,
                'prossima_manutenzione': str(prossima.data_prossima) if prossima and prossima.data_prossima else None,
                'stato_manutenzione': stato_man
            })
        return jsonify(result)
    data = request.get_json()
    m = Macchinario(
        nome=data['nome'], matricola=data.get('matricola'), marca=data.get('marca'),
        modello=data.get('modello'), anno=data.get('anno'), reparto=data.get('reparto'),
        ubicazione=data.get('ubicazione'), note=data.get('note')
    )
    if data.get('data_acquisto'): m.data_acquisto = datetime.strptime(data['data_acquisto'], '%Y-%m-%d').date()
    db.session.add(m)
    db.session.commit()
    return jsonify({'id': m.id, 'ok': True})

@app.route('/api/macchinari/<int:mid>', methods=['PUT', 'DELETE'])
@login_required
def api_macchinario_item(mid):
    m = Macchinario.query.get_or_404(mid)
    if request.method == 'DELETE':
        m.attivo = False
        db.session.commit()
        return jsonify({'ok': True})
    data = request.get_json()
    for k, v in data.items():
        if hasattr(m, k) and k not in ['id']:
            setattr(m, k, v)
    db.session.commit()
    return jsonify({'ok': True})

@app.route('/api/manutenzioni', methods=['GET', 'POST'])
@login_required
def api_manutenzioni():
    if request.method == 'GET':
        mid = request.args.get('macchinario_id')
        q = Manutenzione.query
        if mid: q = q.filter_by(macchinario_id=mid)
        items = q.order_by(Manutenzione.data_prossima).all()
        today = date.today()
        result = []
        for mn in items:
            stato = 'ok'
            if not mn.completata and mn.data_prossima:
                diff = (mn.data_prossima - today).days
                if diff < 0: stato = 'scaduta'
                elif diff <= 14: stato = 'in_scadenza'
            result.append({
                'id': mn.id, 'macchinario_id': mn.macchinario_id,
                'macchinario': mn.macchinario.nome,
                'tipo': mn.tipo, 'descrizione': mn.descrizione,
                'data_esecuzione': str(mn.data_esecuzione) if mn.data_esecuzione else None,
                'data_prossima': str(mn.data_prossima) if mn.data_prossima else None,
                'esecutore': mn.esecutore, 'costo': mn.costo,
                'completata': mn.completata, 'stato': stato
            })
        return jsonify(result)
    data = request.get_json()
    mn = Manutenzione(
        macchinario_id=data['macchinario_id'], tipo=data.get('tipo'),
        descrizione=data.get('descrizione'), esecutore=data.get('esecutore'),
        costo=data.get('costo'), completata=data.get('completata', False), note=data.get('note')
    )
    if data.get('data_esecuzione'): mn.data_esecuzione = datetime.strptime(data['data_esecuzione'], '%Y-%m-%d').date()
    if data.get('data_prossima'): mn.data_prossima = datetime.strptime(data['data_prossima'], '%Y-%m-%d').date()
    db.session.add(mn)
    db.session.commit()
    return jsonify({'id': mn.id, 'ok': True})

@app.route('/api/manutenzioni/<int:mnid>', methods=['PUT', 'DELETE'])
@login_required
def api_manutenzione_item(mnid):
    mn = Manutenzione.query.get_or_404(mnid)
    if request.method == 'DELETE':
        db.session.delete(mn)
        db.session.commit()
        return jsonify({'ok': True})
    data = request.get_json()
    for k, v in data.items():
        if hasattr(mn, k) and k not in ['id']:
            if k in ['data_esecuzione', 'data_prossima'] and v:
                setattr(mn, k, datetime.strptime(v, '%Y-%m-%d').date())
            else:
                setattr(mn, k, v)
    db.session.commit()
    return jsonify({'ok': True})

# ─── API VISITE MEDICHE ───────────────────────────────────────────────────────

@app.route('/api/visite', methods=['GET', 'POST'])
@login_required
def api_visite():
    if request.method == 'GET':
        items = VisitaMedica.query.join(Dipendente).order_by(VisitaMedica.data_scadenza).all()
        today = date.today()
        result = []
        for v in items:
            stato = 'ok'
            if v.data_scadenza:
                diff = (v.data_scadenza - today).days
                if diff < 0: stato = 'scaduta'
                elif diff <= 60: stato = 'in_scadenza'
            result.append({
                'id': v.id, 'dipendente_id': v.dipendente_id,
                'dipendente': f"{v.dipendente.cognome} {v.dipendente.nome}",
                'tipo_visita': v.tipo_visita, 'medico': v.medico,
                'data_visita': str(v.data_visita) if v.data_visita else None,
                'data_scadenza': str(v.data_scadenza) if v.data_scadenza else None,
                'giudizio': v.giudizio, 'stato': stato
            })
        return jsonify(result)
    data = request.get_json()
    v = VisitaMedica(
        dipendente_id=data['dipendente_id'], tipo_visita=data.get('tipo_visita'),
        medico=data.get('medico'), giudizio=data.get('giudizio'), note=data.get('note')
    )
    if data.get('data_visita'): v.data_visita = datetime.strptime(data['data_visita'], '%Y-%m-%d').date()
    if data.get('data_scadenza'): v.data_scadenza = datetime.strptime(data['data_scadenza'], '%Y-%m-%d').date()
    db.session.add(v)
    db.session.commit()
    return jsonify({'id': v.id, 'ok': True})

@app.route('/api/visite/<int:vid>', methods=['PUT', 'DELETE'])
@login_required
def api_visita_item(vid):
    v = VisitaMedica.query.get_or_404(vid)
    if request.method == 'DELETE':
        db.session.delete(v)
        db.session.commit()
        return jsonify({'ok': True})
    data = request.get_json()
    for k, v2 in data.items():
        if hasattr(v, k) and k not in ['id']:
            if k in ['data_visita', 'data_scadenza'] and v2:
                setattr(v, k, datetime.strptime(v2, '%Y-%m-%d').date())
            else:
                setattr(v, k, v2)
    db.session.commit()
    return jsonify({'ok': True})

# ─── API SEGNALAZIONI ─────────────────────────────────────────────────────────

@app.route('/api/segnalazioni', methods=['GET', 'POST'])
@login_required
def api_segnalazioni():
    if request.method == 'GET':
        items = Segnalazione.query.order_by(Segnalazione.data_apertura.desc()).all()
        return jsonify([{
            'id': s.id, 'tipo': s.tipo, 'titolo': s.titolo, 'descrizione': s.descrizione,
            'reparto': s.reparto, 'gravita': s.gravita, 'stato': s.stato,
            'responsabile': s.responsabile,
            'data_apertura': str(s.data_apertura) if s.data_apertura else None,
            'data_chiusura': str(s.data_chiusura) if s.data_chiusura else None,
            'azione_correttiva': s.azione_correttiva
        } for s in items])
    data = request.get_json()
    s = Segnalazione(
        tipo=data.get('tipo', 'segnalazione'), titolo=data['titolo'],
        descrizione=data.get('descrizione'), reparto=data.get('reparto'),
        gravita=data.get('gravita', 'media'), stato=data.get('stato', 'aperta'),
        responsabile=data.get('responsabile'), azione_correttiva=data.get('azione_correttiva'),
        creato_da=session['user_id'], note=data.get('note')
    )
    if data.get('data_apertura'): s.data_apertura = datetime.strptime(data['data_apertura'], '%Y-%m-%d').date()
    if data.get('data_chiusura'): s.data_chiusura = datetime.strptime(data['data_chiusura'], '%Y-%m-%d').date()
    db.session.add(s)
    db.session.commit()
    return jsonify({'id': s.id, 'ok': True})

@app.route('/api/segnalazioni/<int:sid>', methods=['PUT', 'DELETE'])
@login_required
def api_segnalazione_item(sid):
    s = Segnalazione.query.get_or_404(sid)
    if request.method == 'DELETE':
        db.session.delete(s)
        db.session.commit()
        return jsonify({'ok': True})
    data = request.get_json()
    for k, v in data.items():
        if hasattr(s, k) and k not in ['id']:
            if k in ['data_apertura', 'data_chiusura'] and v:
                setattr(s, k, datetime.strptime(v, '%Y-%m-%d').date())
            else:
                setattr(s, k, v)
    db.session.commit()
    return jsonify({'ok': True})

# ─── API UTENTI ───────────────────────────────────────────────────────────────

@app.route('/api/utenti', methods=['GET', 'POST'])
@login_required
def api_utenti():
    if request.method == 'GET':
        utenti = Utente.query.filter_by(attivo=True).all()
        return jsonify([{
            'id': u.id, 'username': u.username, 'nome': u.nome,
            'cognome': u.cognome, 'email': u.email, 'ruolo': u.ruolo
        } for u in utenti])
    data = request.get_json()
    u = Utente(
        username=data['username'], nome=data.get('nome'), cognome=data.get('cognome'),
        email=data.get('email'), ruolo=data.get('ruolo', 'operatore'),
        password_hash=generate_password_hash(data['password'])
    )
    db.session.add(u)
    db.session.commit()
    return jsonify({'id': u.id, 'ok': True})

@app.route('/api/utenti/<int:uid>', methods=['PUT', 'DELETE'])
@login_required
def api_utente_item(uid):
    u = Utente.query.get_or_404(uid)
    if request.method == 'DELETE':
        u.attivo = False
        db.session.commit()
        return jsonify({'ok': True})
    data = request.get_json()
    for k, v in data.items():
        if k == 'password' and v:
            u.password_hash = generate_password_hash(v)
        elif hasattr(u, k) and k not in ['id', 'password_hash']:
            setattr(u, k, v)
    db.session.commit()
    return jsonify({'ok': True})

# ─── API DASHBOARD ────────────────────────────────────────────────────────────

@app.route('/api/dashboard')
@login_required
def api_dashboard():
    today = date.today()
    soon = today + timedelta(days=30)
    
    scad_formazione = Formazione.query.filter(
        Formazione.data_scadenza <= soon, Formazione.data_scadenza >= today).count()
    scad_dpi = DPI.query.filter(
        DPI.data_scadenza <= soon, DPI.data_scadenza >= today).count()
    scad_visite = VisitaMedica.query.filter(
        VisitaMedica.data_scadenza <= today + timedelta(days=60),
        VisitaMedica.data_scadenza >= today).count()
    scad_man = Manutenzione.query.filter(
        Manutenzione.data_prossima <= today + timedelta(days=14),
        Manutenzione.data_prossima >= today,
        Manutenzione.completata == False).count()
    
    nc_aperte = Segnalazione.query.filter_by(tipo='nc', stato='aperta').count()
    segnalazioni_aperte = Segnalazione.query.filter_by(tipo='segnalazione', stato='aperta').count()
    
    dip_attivi = Dipendente.query.filter_by(attivo=True).count()
    macchinari_attivi = Macchinario.query.filter_by(attivo=True).count()

    formazione_mese = db.session.query(
        db.func.strftime('%m', Formazione.data_corso).label('mese'),
        db.func.count().label('cnt')
    ).filter(
        db.func.strftime('%Y', Formazione.data_corso) == str(today.year)
    ).group_by('mese').all()

    segnalazioni_tipo = db.session.query(
        Segnalazione.tipo, db.func.count().label('cnt')
    ).group_by(Segnalazione.tipo).all()

    return jsonify({
        'scadenze': {
            'formazione': scad_formazione,
            'dpi': scad_dpi,
            'visite': scad_visite,
            'manutenzioni': scad_man
        },
        'nc_aperte': nc_aperte,
        'segnalazioni_aperte': segnalazioni_aperte,
        'dipendenti': dip_attivi,
        'macchinari': macchinari_attivi,
        'formazione_mese': [{'mese': r.mese, 'cnt': r.cnt} for r in formazione_mese],
        'segnalazioni_tipo': [{'tipo': r.tipo, 'cnt': r.cnt} for r in segnalazioni_tipo]
    })

# ─── CHAT (WebSocket) ─────────────────────────────────────────────────────────

@app.route('/api/messaggi', methods=['GET'])
@login_required
def api_messaggi():
    room = request.args.get('room', 'generale')
    msgs = Messaggio.query.filter_by(room=room).order_by(Messaggio.inviato_il).limit(100).all()
    return jsonify([{
        'id': m.id,
        'mittente': f"{m.mittente.nome} {m.mittente.cognome}",
        'mittente_id': m.mittente_id,
        'testo': m.testo,
        'allegato': m.allegato,
        'allegato_nome': m.allegato_nome,
        'inviato_il': m.inviato_il.strftime('%d/%m/%Y %H:%M')
    } for m in msgs])

@socketio.on('join')
def on_join(data):
    room = data.get('room', 'generale')
    join_room(room)

@socketio.on('messaggio')
def on_messaggio(data):
    if 'user_id' not in session:
        return
    u = Utente.query.get(session['user_id'])
    m = Messaggio(
        mittente_id=session['user_id'],
        room=data.get('room', 'generale'),
        testo=data.get('testo', '')
    )
    db.session.add(m)
    db.session.commit()
    emit('nuovo_messaggio', {
        'id': m.id,
        'mittente': f"{u.nome} {u.cognome}",
        'mittente_id': u.id,
        'testo': m.testo,
        'inviato_il': m.inviato_il.strftime('%d/%m/%Y %H:%M')
    }, room=data.get('room', 'generale'))

@app.route('/api/upload', methods=['POST'])
@login_required
def upload_file():
    if 'file' not in request.files:
        return jsonify({'ok': False, 'msg': 'Nessun file'}), 400
    file = request.files['file']
    if file and allowed_file(file.filename):
        filename = secure_filename(f"{datetime.now().timestamp()}_{file.filename}")
        path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(path)
        return jsonify({'ok': True, 'filename': filename, 'url': f'/static/uploads/{filename}'})
    return jsonify({'ok': False, 'msg': 'Tipo file non consentito'}), 400

@app.route('/static/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# ─── INIT DB ──────────────────────────────────────────────────────────────────

def init_db():
    with app.app_context():
        db.create_all()
        if not Utente.query.filter_by(username='admin').first():
            admin = Utente(
                username='admin',
                password_hash=generate_password_hash('AlaHSE2024!'),
                nome='Luca', cognome='DAngelo',
                email='luca@alacucine.sm',
                ruolo='admin'
            )
            db.session.add(admin)
            db.session.commit()
            print("✓ Admin creato: admin / AlaHSE2024!")

if __name__ == '__main__':
    init_db()
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)
