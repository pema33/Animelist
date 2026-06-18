# Animelist — Flask Anime List App

![Python](https://img.shields.io/badge/python-3.9%2B-blue?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/flask-3.0%2B-black?logo=flask&logoColor=white)
![Docker](https://img.shields.io/badge/docker-supported-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/license-GPLv3-blue)

## Setup

```bash
pip install -r requirements.txt
python app.py
```

Then open http://localhost:5000

## Production (Docker + gunicorn)

```bash
./build.sh
docker run -d -p 5000:5000 -v animelist-data:/data --name animelist --restart unless-stopped animelist:latest
```

The container runs the app under `gunicorn` on port 5002 with the SQLite
database stored at `/data/anitrack.db` (persisted via the `animelist-data`
volume).

## Default credentials
- Username: `admin`
- Password: `9lS3%9J5jVD#`

## Features
- SQLite database (`animelist.db`) created automatically on first run
- Anime thumbnails fetched automatically from MyAnimeList via Jikan API
- Public view (no login needed) — guests can browse the list
- Logged-in users can add/edit/delete anime and update episode progress
- Status tracking: Watching / Plan to Watch / Completed / On Hold / Dropped
- Star ratings (1–5), episode progress tracker
- Filter by status, sort by title/score/episodes/date added
- Table and grid view

## Change password
Connect to `animelist.db` with any SQLite client, then:
```sql
UPDATE users SET password_hash = '<new_hash>' WHERE username = 'admin';
```
Or add a `/change_password` route as needed.

## License
This project is licensed under the [GNU General Public License v3.0](LICENSE).
