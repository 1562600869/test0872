#!/usr/bin/env python3
import sqlite3
import json
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timedelta

DB_PATH = 'club.db'

VALID_SKILL_LEVELS = {'白水1级', '白水2级', '白水3级', '海水', '休闲'}
VALID_BOAT_TYPES = {'皮划艇', '独木舟', '充气艇'}
VALID_BOAT_STATUSES = {'可用', '维修中', '借出'}
VALID_WATER_TYPES = {'湖泊', '河流', '海洋', '水库'}

def validate_skill_level(skill_level):
    return skill_level in VALID_SKILL_LEVELS

def validate_boat_type(boat_type):
    return boat_type in VALID_BOAT_TYPES

def validate_boat_status(status):
    return status in VALID_BOAT_STATUSES

def validate_water_type(water_type):
    return water_type in VALID_WATER_TYPES

def validate_duration(duration):
    try:
        d = float(duration)
        return d > 0 and d == int(d)
    except (ValueError, TypeError):
        return False

def check_boats_available(boat_ids):
    if not boat_ids:
        return True
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    placeholders = ','.join('?' * len(boat_ids))
    c.execute(f'SELECT id, status FROM boats WHERE id IN ({placeholders})', boat_ids)
    boats = c.fetchall()
    conn.close()
    for boat in boats:
        if boat[1] != '可用':
            return False
    return len(boats) == len(boat_ids)

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS members
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  nickname TEXT NOT NULL,
                  skill_level TEXT NOT NULL)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS boats
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL,
                  type TEXT NOT NULL,
                  status TEXT NOT NULL)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS activities
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  date TEXT NOT NULL,
                  route_name TEXT NOT NULL,
                  duration_hours REAL NOT NULL,
                  water_type TEXT NOT NULL)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS activity_members
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  activity_id INTEGER NOT NULL,
                  member_id INTEGER NOT NULL,
                  FOREIGN KEY (activity_id) REFERENCES activities(id),
                  FOREIGN KEY (member_id) REFERENCES members(id))''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS activity_boats
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  activity_id INTEGER NOT NULL,
                  boat_id INTEGER NOT NULL,
                  FOREIGN KEY (activity_id) REFERENCES activities(id),
                  FOREIGN KEY (boat_id) REFERENCES boats(id))''')
    
    conn.commit()
    conn.close()

class ClubHandler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        path = self.path.split('?')[0]
        
        if path == '/':
            self.send_file('index.html', 'text/html')
        elif path == '/api/members':
            self.get_members()
        elif path == '/api/boats':
            self.get_boats()
        elif path == '/api/activities':
            self.get_activities()
        elif path.startswith('/api/boat/') and path.endswith('/stats'):
            boat_id = int(path.split('/')[3])
            self.get_boat_stats(boat_id)
        elif path.startswith('/api/member/') and path.endswith('/history'):
            member_id = int(path.split('/')[3])
            self.get_member_history(member_id)
        else:
            self.send_response(404)
            self.end_headers()

    def send_file(self, filename, content_type):
        if os.path.exists(filename):
            with open(filename, 'r', encoding='utf-8') as f:
                content = f.read()
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.end_headers()
            self.wfile.write(content.encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

    def get_members(self):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT id, nickname, skill_level FROM members')
        members = [{'id': r[0], 'nickname': r[1], 'skill_level': r[2]} for r in c.fetchall()]
        conn.close()
        self.send_json(members)

    def get_boats(self):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT id, name, type, status FROM boats')
        boats = [{'id': r[0], 'name': r[1], 'type': r[2], 'status': r[3]} for r in c.fetchall()]
        conn.close()
        self.send_json(boats)

    def get_activities(self):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT id, date, route_name, duration_hours, water_type FROM activities ORDER BY date DESC')
        activities = []
        for r in c.fetchall():
            activity_id = r[0]
            
            c.execute('''SELECT m.id, m.nickname FROM activity_members am
                         JOIN members m ON am.member_id = m.id
                         WHERE am.activity_id = ?''', (activity_id,))
            members = [{'id': m[0], 'nickname': m[1]} for m in c.fetchall()]
            
            c.execute('''SELECT b.id, b.name FROM activity_boats ab
                         JOIN boats b ON ab.boat_id = b.id
                         WHERE ab.activity_id = ?''', (activity_id,))
            boats = [{'id': b[0], 'name': b[1]} for b in c.fetchall()]
            
            activities.append({
                'id': activity_id,
                'date': r[1],
                'route_name': r[2],
                'duration_hours': r[3],
                'water_type': r[4],
                'members': members,
                'boats': boats
            })
        conn.close()
        self.send_json(activities)

    def get_boat_stats(self, boat_id):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        now = datetime.now()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        month_str = month_start.strftime('%Y-%m-%d')
        
        c.execute('''SELECT COUNT(DISTINCT a.id), SUM(a.duration_hours)
                     FROM activities a
                     JOIN activity_boats ab ON a.id = ab.activity_id
                     WHERE ab.boat_id = ? AND a.date >= ?''', (boat_id, month_str))
        result = c.fetchone()
        
        conn.close()
        self.send_json({
            'count': result[0] or 0,
            'total_hours': result[1] or 0
        })

    def get_member_history(self, member_id):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        c.execute('''SELECT a.id, a.date, a.route_name, a.duration_hours, a.water_type
                     FROM activities a
                     JOIN activity_members am ON a.id = am.activity_id
                     WHERE am.member_id = ?
                     ORDER BY a.date DESC''', (member_id,))
        
        activities = []
        for r in c.fetchall():
            activity_id = r[0]
            
            c.execute('''SELECT b.id, b.name FROM activity_boats ab
                         JOIN boats b ON ab.boat_id = b.id
                         WHERE ab.activity_id = ?''', (activity_id,))
            boats = [{'id': b[0], 'name': b[1]} for b in c.fetchall()]
            
            activities.append({
                'id': activity_id,
                'date': r[1],
                'route_name': r[2],
                'duration_hours': r[3],
                'water_type': r[4],
                'boats': boats
            })
        
        conn.close()
        self.send_json(activities)

    def do_POST(self):
        path = self.path
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8')
        data = json.loads(body) if body else {}
        
        if path == '/api/members':
            self.create_member(data)
        elif path == '/api/boats':
            self.create_boat(data)
        elif path == '/api/activities':
            self.create_activity(data)
        else:
            self.send_response(404)
            self.end_headers()

    def create_member(self, data):
        if not validate_skill_level(data.get('skill_level', '')):
            self.send_json({'error': '技术等级必须是：白水1级、白水2级、白水3级、海水、休闲'}, status=400)
            return
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('INSERT INTO members (nickname, skill_level) VALUES (?, ?)',
                  (data['nickname'], data['skill_level']))
        member_id = c.lastrowid
        conn.commit()
        conn.close()
        self.send_json({'id': member_id, 'nickname': data['nickname'], 'skill_level': data['skill_level']})

    def create_boat(self, data):
        if not validate_boat_type(data.get('type', '')):
            self.send_json({'error': '艇类型必须是：皮划艇、独木舟、充气艇'}, status=400)
            return
        if not validate_boat_status(data.get('status', '')):
            self.send_json({'error': '艇状态必须是：可用、维修中、借出'}, status=400)
            return
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('INSERT INTO boats (name, type, status) VALUES (?, ?, ?)',
                  (data['name'], data['type'], data['status']))
        boat_id = c.lastrowid
        conn.commit()
        conn.close()
        self.send_json({'id': boat_id, 'name': data['name'], 'type': data['type'], 'status': data['status']})

    def create_activity(self, data):
        if not validate_water_type(data.get('water_type', '')):
            self.send_json({'error': '水域类型必须是：湖泊、河流、海洋、水库'}, status=400)
            return
        if not validate_duration(data.get('duration_hours')):
            self.send_json({'error': '活动时长必须是正整数'}, status=400)
            return
        boat_ids = data.get('boat_ids', [])
        if boat_ids and not check_boats_available(boat_ids):
            self.send_json({'error': '使用的艇状态必须是「可用」'}, status=400)
            return
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('INSERT INTO activities (date, route_name, duration_hours, water_type) VALUES (?, ?, ?, ?)',
                  (data['date'], data['route_name'], int(data['duration_hours']), data['water_type']))
        activity_id = c.lastrowid
        
        for member_id in data.get('member_ids', []):
            c.execute('INSERT INTO activity_members (activity_id, member_id) VALUES (?, ?)',
                      (activity_id, member_id))
        
        for boat_id in boat_ids:
            c.execute('INSERT INTO activity_boats (activity_id, boat_id) VALUES (?, ?)',
                      (activity_id, boat_id))
        
        conn.commit()
        conn.close()
        self.send_json({'id': activity_id})

    def do_PUT(self):
        path = self.path
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8')
        data = json.loads(body) if body else {}
        
        if path.startswith('/api/members/'):
            member_id = int(path.split('/')[-1])
            self.update_member(member_id, data)
        elif path.startswith('/api/boats/'):
            boat_id = int(path.split('/')[-1])
            self.update_boat(boat_id, data)
        else:
            self.send_response(404)
            self.end_headers()

    def update_member(self, member_id, data):
        if not validate_skill_level(data.get('skill_level', '')):
            self.send_json({'error': '技术等级必须是：白水1级、白水2级、白水3级、海水、休闲'}, status=400)
            return
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('UPDATE members SET nickname = ?, skill_level = ? WHERE id = ?',
                  (data['nickname'], data['skill_level'], member_id))
        conn.commit()
        conn.close()
        self.send_json({'id': member_id, 'nickname': data['nickname'], 'skill_level': data['skill_level']})

    def update_boat(self, boat_id, data):
        if not validate_boat_type(data.get('type', '')):
            self.send_json({'error': '艇类型必须是：皮划艇、独木舟、充气艇'}, status=400)
            return
        if not validate_boat_status(data.get('status', '')):
            self.send_json({'error': '艇状态必须是：可用、维修中、借出'}, status=400)
            return
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('UPDATE boats SET name = ?, type = ?, status = ? WHERE id = ?',
                  (data['name'], data['type'], data['status'], boat_id))
        conn.commit()
        conn.close()
        self.send_json({'id': boat_id, 'name': data['name'], 'type': data['type'], 'status': data['status']})

    def do_DELETE(self):
        path = self.path
        
        if path.startswith('/api/members/'):
            member_id = int(path.split('/')[-1])
            self.delete_member(member_id)
        elif path.startswith('/api/boats/'):
            boat_id = int(path.split('/')[-1])
            self.delete_boat(boat_id)
        elif path.startswith('/api/activities/'):
            activity_id = int(path.split('/')[-1])
            self.delete_activity(activity_id)
        else:
            self.send_response(404)
            self.end_headers()

    def delete_member(self, member_id):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('DELETE FROM activity_members WHERE member_id = ?', (member_id,))
        c.execute('DELETE FROM members WHERE id = ?', (member_id,))
        conn.commit()
        conn.close()
        self.send_json({'success': True})

    def delete_boat(self, boat_id):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('DELETE FROM activity_boats WHERE boat_id = ?', (boat_id,))
        c.execute('DELETE FROM boats WHERE id = ?', (boat_id,))
        conn.commit()
        conn.close()
        self.send_json({'success': True})

    def delete_activity(self, activity_id):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('DELETE FROM activity_members WHERE activity_id = ?', (activity_id,))
        c.execute('DELETE FROM activity_boats WHERE activity_id = ?', (activity_id,))
        c.execute('DELETE FROM activities WHERE id = ?', (activity_id,))
        conn.commit()
        conn.close()
        self.send_json({'success': True})

    def log_message(self, format, *args):
        pass

if __name__ == '__main__':
    init_db()
    server = HTTPServer(('localhost', 5200), ClubHandler)
    print('Server running at http://localhost:5200')
    server.serve_forever()
