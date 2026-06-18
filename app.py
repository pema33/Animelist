import sqlite3
import os
import requests
import time
import threading
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for,
                   session, jsonify, g)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

_key_file = os.path.join(os.path.dirname(__file__), '.secret_key')
try:
    with open(_key_file, 'rb') as _f:
        app.secret_key = _f.read()
except FileNotFoundError:
    app.secret_key = os.urandom(32)
    with open(_key_file, 'wb') as _f:
        _f.write(app.secret_key)

DB_PATH = os.environ.get('DB_PATH', os.path.join(os.path.dirname(__file__), 'animelist.db'))

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA journal_mode=WAL')
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db:
        db.close()

def init_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS anime (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT "Plan to Watch",
            eps_watched INTEGER DEFAULT 0,
            eps_total INTEGER DEFAULT 0,
            score INTEGER DEFAULT 0,
            notes TEXT DEFAULT "",
            thumbnail_url TEXT DEFAULT "",
            mal_id INTEGER DEFAULT 0,
            added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    ''')
    cur = db.execute('SELECT COUNT(*) FROM users')
    if cur.fetchone()[0] == 0:
        db.execute(
            'INSERT INTO users (username, password_hash) VALUES (?, ?)',
            ('admin', generate_password_hash('9lS3%9J5jVD#'))
        )
    db.commit()
    db.close()

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def current_user():
    if 'user_id' not in session:
        return None
    return get_db().execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()

_jikan_lock = threading.Lock()
_jikan_last = 0

def _jikan_get(params):
    global _jikan_last
    with _jikan_lock:
        now = time.time()
        wait = 1.1 - (now - _jikan_last)
        if wait > 0:
            time.sleep(wait)
        _jikan_last = time.time()
    r = requests.get('https://api.jikan.moe/v4/anime', params=params, timeout=8)
    r.raise_for_status()
    return r.json()

def search_anime_jikan(title):
    try:
        data = _jikan_get({'q': title, 'limit': 1})
        if data.get('data'):
            item = data['data'][0]
            return {
                'mal_id': item.get('mal_id', 0),
                'thumbnail': item.get('images', {}).get('jpg', {}).get('image_url', ''),
                'eps_total': item.get('episodes') or 0,
            }
    except Exception:
        pass
    return {'mal_id': 0, 'thumbnail': '', 'eps_total': 0}

def search_anime_suggestions(query):
    try:
        data = _jikan_get({'q': query, 'limit': 8})
        results = []
        for item in data.get('data', []):
            results.append({
                'mal_id': item.get('mal_id', 0),
                'title': item.get('title', ''),
                'title_english': item.get('title_english') or '',
                'thumbnail': item.get('images', {}).get('jpg', {}).get('image_url', ''),
                'eps_total': item.get('episodes') or 0,
                'year': item.get('year') or '',
                'type': item.get('type', ''),
            })
        return results
    except Exception:
        return []

@app.route('/')
def root():
    return redirect(url_for('index'))

@app.route('/animelist')
def index():
    db = get_db()
    user = current_user()
    admin = db.execute("SELECT * FROM users WHERE username='admin'").fetchone()
    if not admin:
        return redirect(url_for('login'))

    status_filter = request.args.get('status', 'All')
    sort = request.args.get('sort', 'added')
    q = request.args.get('q', '')

    query = 'SELECT * FROM anime WHERE user_id = ?'
    params = [admin['id']]
    if status_filter != 'All':
        query += ' AND status = ?'
        params.append(status_filter)
    if q:
        query += ' AND title LIKE ?'
        params.append(f'%{q}%')

    order = {'title': 'title COLLATE NOCASE ASC', 'score': 'score DESC, added_at DESC',
             'episodes': 'eps_watched DESC', 'added': 'added_at DESC'}.get(sort, 'added_at DESC')
    query += f' ORDER BY {order}'
    anime_list = db.execute(query, params).fetchall()

    counts = {}
    for s in ['Watching', 'Plan to Watch', 'Completed', 'On Hold', 'Dropped']:
        counts[s] = db.execute('SELECT COUNT(*) FROM anime WHERE user_id=? AND status=?',
                               (admin['id'], s)).fetchone()[0]
    counts['All'] = sum(counts.values())

    eps = db.execute('SELECT SUM(eps_watched) FROM anime WHERE user_id=?', (admin['id'],)).fetchone()[0] or 0
    avg = db.execute('SELECT AVG(score) FROM anime WHERE user_id=? AND score>0', (admin['id'],)).fetchone()[0]
    stats = {'total': counts['All'], 'completed': counts['Completed'],
             'watching': counts['Watching'], 'eps': eps,
             'avg_score': f'{avg:.1f}' if avg else None}

    return render_template('index.html', anime_list=anime_list, counts=counts,
                           stats=stats, status_filter=status_filter,
                           sort=sort, q=q, user=user)

@app.route('/animelist/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('index'))
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        db = get_db()
        u = db.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        if u and check_password_hash(u['password_hash'], password):
            session.permanent = True
            session['user_id'] = u['id']
            session['username'] = u['username']
            return redirect(url_for('index'))
        error = 'Incorrect username or password.'
    return render_template('login.html', error=error)

@app.route('/animelist/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/animelist/anime/add', methods=['POST'])
@login_required
def add_anime():
    title = request.form.get('title', '').strip()
    if not title:
        return jsonify({'error': 'Title required'}), 400
    status = request.form.get('status', 'Plan to Watch')
    eps_watched = int(request.form.get('eps_watched', 0) or 0)
    eps_total = int(request.form.get('eps_total', 0) or 0)
    score = int(request.form.get('score', 0) or 0)
    notes = request.form.get('notes', '').strip()
    jikan = search_anime_jikan(title)
    thumbnail = jikan['thumbnail']
    mal_id = jikan['mal_id']
    if not eps_total and jikan['eps_total']:
        eps_total = jikan['eps_total']
    db = get_db()
    cur = db.execute(
        '''INSERT INTO anime (user_id,title,status,eps_watched,eps_total,score,notes,thumbnail_url,mal_id)
           VALUES (?,?,?,?,?,?,?,?,?)''',
        (session['user_id'], title, status, eps_watched, eps_total, score, notes, thumbnail, mal_id))
    db.commit()
    return jsonify({'ok': True, 'thumbnail': thumbnail, 'id': cur.lastrowid,
                    'eps_total': eps_total})

@app.route('/animelist/anime/<int:anime_id>/edit', methods=['POST'])
@login_required
def edit_anime(anime_id):
    db = get_db()
    anime = db.execute('SELECT * FROM anime WHERE id=? AND user_id=?',
                       (anime_id, session['user_id'])).fetchone()
    if not anime:
        return jsonify({'error': 'Not found'}), 404
    title = request.form.get('title', '').strip() or anime['title']
    status = request.form.get('status', anime['status'])
    eps_watched = int(request.form.get('eps_watched', 0) or 0)
    eps_total = int(request.form.get('eps_total', 0) or 0)
    score = int(request.form.get('score', 0) or 0)
    notes = request.form.get('notes', '').strip()
    thumbnail = anime['thumbnail_url']
    mal_id = anime['mal_id']
    if title != anime['title']:
        jikan = search_anime_jikan(title)
        thumbnail = jikan['thumbnail'] or thumbnail
        mal_id = jikan['mal_id'] or mal_id
        if not eps_total and jikan['eps_total']:
            eps_total = jikan['eps_total']
    db.execute(
        '''UPDATE anime SET title=?,status=?,eps_watched=?,eps_total=?,score=?,notes=?,
           thumbnail_url=?,mal_id=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND user_id=?''',
        (title, status, eps_watched, eps_total, score, notes, thumbnail, mal_id,
         anime_id, session['user_id']))
    db.commit()
    return jsonify({'ok': True, 'thumbnail': thumbnail, 'eps_total': eps_total})

@app.route('/animelist/anime/<int:anime_id>/delete', methods=['POST'])
@login_required
def delete_anime(anime_id):
    db = get_db()
    db.execute('DELETE FROM anime WHERE id=? AND user_id=?', (anime_id, session['user_id']))
    db.commit()
    return jsonify({'ok': True})

@app.route('/animelist/anime/<int:anime_id>/episode', methods=['POST'])
@login_required
def update_episode(anime_id):
    delta = int(request.form.get('delta', 0))
    db = get_db()
    anime = db.execute('SELECT * FROM anime WHERE id=? AND user_id=?',
                       (anime_id, session['user_id'])).fetchone()
    if not anime:
        return jsonify({'error': 'Not found'}), 404
    new_eps = max(0, (anime['eps_watched'] or 0) + delta)
    if anime['eps_total'] and new_eps > anime['eps_total']:
        new_eps = anime['eps_total']
    db.execute('UPDATE anime SET eps_watched=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',
               (new_eps, anime_id))
    db.commit()
    return jsonify({'ok': True, 'eps_watched': new_eps})

@app.route('/animelist/anime/<int:anime_id>/score', methods=['POST'])
@login_required
def update_score(anime_id):
    score = int(request.form.get('score', 0))
    db = get_db()
    db.execute('UPDATE anime SET score=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND user_id=?',
               (score, anime_id, session['user_id']))
    db.commit()
    return jsonify({'ok': True})

@app.route('/animelist/anime/<int:anime_id>/data')
def anime_data(anime_id):
    db = get_db()
    admin = db.execute("SELECT * FROM users WHERE username='admin'").fetchone()
    a = db.execute('SELECT * FROM anime WHERE id=? AND user_id=?',
                   (anime_id, admin['id'])).fetchone()
    if not a:
        return jsonify({'error': 'Not found'}), 404
    return jsonify({
        'id': a['id'], 'title': a['title'], 'status': a['status'],
        'eps_watched': a['eps_watched'], 'eps_total': a['eps_total'],
        'score': a['score'], 'notes': a['notes'], 'thumbnail_url': a['thumbnail_url'],
    })

@app.route('/animelist/anime/search_suggestions')
@login_required
def search_suggestions():
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify([])
    return jsonify(search_anime_suggestions(q))

@app.route('/animelist/anime/preview_thumb', methods=['POST'])
@login_required
def preview_thumb():
    title = request.form.get('title', '').strip()
    if not title:
        return jsonify({'thumbnail': '', 'eps_total': 0})
    jikan = search_anime_jikan(title)
    return jsonify({'thumbnail': jikan['thumbnail'], 'eps_total': jikan['eps_total'],
                    'mal_id': jikan['mal_id']})

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
