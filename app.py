"""
赛博学习管家 - 完整后端
所有配置从 settings.json 读取，前端可通过 API 修改配置
包含：视觉监督、窗口检测、标签页抓取、语音监听、AI对话、日程、看板、复盘等
"""

import cv2
import mediapipe as mp
import pygetwindow as gw
import threading
import time
import sqlite3
import json
import os
from datetime import datetime
from flask import Flask, render_template, request, jsonify
import keyboard
import uiautomation as auto
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from comtypes import CLSCTX_ALL
import requests

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this'

# ============================================================
# 加载统一配置 settings.json
# ============================================================
DEFAULT_SETTINGS = {
    "camera_index": 0,
    "focus_duration_minutes": 25,
    "force_rest_interval_minutes": 120,
    "force_rest_duration_minutes": 15,
    "exempt_duration_seconds": 180,
    "distract_threshold_seconds": 3,
    "study_keywords": [
        "公式", "定理", "理解", "背", "读", "算", "推导", "证明",
        "函数", "导数", "积分", "英语", "单词", "语法", "阅读",
        "高数", "线代", "概率", "编程", "代码", "debug"
    ],
    "blocked_sites": [
        "youtube.com", "bilibili.com", "douyin.com",
        "zhihu.com", "weibo.com", "qq.com", "tieba.baidu.com",
        "douyu.com", "huya.com", "tiktok.com"
    ],
    "allowed_window_keywords": [
        "code", "pdf", "word", "excel", "powerpoint",
        "github", "vscode", "pycharm", "typora", "notion"
    ],
    "llm_mode": "local",          # 'local' 或 'cloud'
    "api_key": ""                 # DeepSeek API Key (云端模式需要)
}

def load_settings():
    try:
        with open('settings.json', 'r', encoding='utf-8') as f:
            loaded = json.load(f)
        # 补全缺失的默认值
        for key in DEFAULT_SETTINGS:
            if key not in loaded:
                loaded[key] = DEFAULT_SETTINGS[key]
        return loaded
    except FileNotFoundError:
        # 创建默认配置文件
        with open('settings.json', 'w', encoding='utf-8') as f:
            json.dump(DEFAULT_SETTINGS, f, ensure_ascii=False, indent=2)
        return DEFAULT_SETTINGS

SETTINGS = load_settings()

# 将配置赋值给全局变量以便使用
CAMERA_INDEX = SETTINGS['camera_index']
FOCUS_DURATION = SETTINGS['focus_duration_minutes']
FORCE_REST_INTERVAL = SETTINGS['force_rest_interval_minutes']
FORCE_REST_DURATION = SETTINGS['force_rest_duration_minutes']
EXEMPT_DURATION = SETTINGS['exempt_duration_seconds']
DISTRACT_THRESHOLD = SETTINGS['distract_threshold_seconds']
STUDY_KEYWORDS = SETTINGS['study_keywords']
BLOCKED_SITES = SETTINGS['blocked_sites']
ALLOWED_WINDOW_KEYWORDS = SETTINGS['allowed_window_keywords']
LLM_MODE = SETTINGS['llm_mode']
API_KEY = SETTINGS['api_key']

# ============================================================
# 全局状态
# ============================================================
state = {
    'mode': None,
    'task_name': '',
    'category': '',
    'is_running': False,
    'is_exempt': False,
    'exempt_until': 0,
    'focus_minutes': 0,
    'distract_count': 0,
    'distract_level': 0,
    'last_distract_time': 0,
    'head_status': '等待开始',
    'window_title': '',
    'browser_url': '',
    'start_time': None,
    'is_voice_speaking': False,
    'is_resting': False,
    'rest_start': None,
    'total_rest_minutes': 0,
    'original_volume': 0,
    'is_muted': False,
    'last_save_time': 0,
}

# ============================================================
# 数据库初始化
# ============================================================
def init_db():
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_name TEXT, category TEXT, mode TEXT,
        start_time TEXT, end_time TEXT,
        duration_minutes INTEGER,
        distract_count INTEGER,
        is_completed INTEGER,
        notes TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS schedule (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        day_of_week INTEGER,
        start_time TEXT,
        end_time TEXT,
        task_name TEXT,
        category TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS todos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        task_name TEXT,
        category TEXT,
        is_done INTEGER DEFAULT 0
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS distractions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER,
        timestamp TEXT,
        reason TEXT,
        is_deleted INTEGER DEFAULT 0
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS daily_activities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        hour INTEGER,
        minute INTEGER,
        window_title TEXT,
        browser_url TEXT,
        is_focus INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS error_feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        subject TEXT,
        error_tags TEXT,
        notes TEXT
    )''')
    conn.commit()
    conn.close()

init_db()

# ============================================================
# 音频控制
# ============================================================
def get_volume_controller():
    devices = AudioUtilities.GetSpeakers()
    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return interface.QueryInterface(IAudioEndpointVolume)

def mute_system_volume():
    try:
        controller = get_volume_controller()
        state['original_volume'] = controller.GetMasterVolumeLevelScalar()
        controller.SetMasterVolumeLevelScalar(0.0, None)
        state['is_muted'] = True
        return True
    except Exception as e:
        print(f"⚠️ 静音失败: {e}")
        return False

def unmute_system_volume():
    try:
        controller = get_volume_controller()
        controller.SetMasterVolumeLevelScalar(state['original_volume'], None)
        state['is_muted'] = False
        return True
    except Exception as e:
        print(f"⚠️ 恢复音量失败: {e}")
        return False

# ============================================================
# 窗口与浏览器检测
# ============================================================
def get_active_window_title():
    try:
        window = gw.getActiveWindow()
        return window.title if window else '未知窗口'
    except:
        return '未知窗口'

def get_browser_url():
    """通过 uiautomation 读取 Chrome/Edge 地址栏 URL"""
    try:
        for process_name in ['chrome', 'msedge']:
            root = auto.GetRootControl()
            for win in root.GetChildren():
                if process_name in win.Name.lower():
                    edit = win.FindFirstControl(
                        lambda c: c.ControlType == auto.ControlType.EditControl 
                        and '地址' in c.Name
                    )
                    if edit:
                        url = edit.GetValuePattern().Value
                        if url and url.startswith('http'):
                            return url
    except:
        pass
    return None

def is_distracting_url(url):
    if not url:
        return False
    url_lower = url.lower()
    for site in BLOCKED_SITES:
        if site in url_lower:
            return True
    return False

def is_allowed_window(title):
    """检查窗口标题是否包含白名单关键词（辅助判断）"""
    if not title:
        return False
    title_lower = title.lower()
    for kw in ALLOWED_WINDOW_KEYWORDS:
        if kw in title_lower:
            return True
    return False

# ============================================================
# MediaPipe 人体检测线程
# ============================================================
mp_pose = mp.solutions.pose
pose = mp_pose.Pose(min_detection_confidence=0.5, min_tracking_confidence=0.5)

def detect_loop():
    cap = None
    while True:
        if cap is None:
            try:
                cap = cv2.VideoCapture(CAMERA_INDEX)
                if not cap.isOpened():
                    print(f"⚠️ 摄像头 {CAMERA_INDEX} 未找到，等待重试...")
                    time.sleep(5)
                    continue
            except:
                time.sleep(5)
                continue

        if not state['is_running'] or state['is_exempt'] or state['is_resting']:
            time.sleep(0.5)
            continue

        ret, frame = cap.read()
        if not ret:
            time.sleep(0.5)
            continue

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = pose.process(rgb)

        # ----- 书本模式 -----
        if state['mode'] == 'book':
            if result.pose_landmarks:
                nose = result.pose_landmarks.landmark[0]
                shoulder = result.pose_landmarks.landmark[11]
                left_wrist = result.pose_landmarks.landmark[15]
                right_wrist = result.pose_landmarks.landmark[16]

                if nose.y < shoulder.y - 0.03:
                    state['head_status'] = '📖 专注看书'
                    # 判断是否疑似玩手机（双手靠近）
                    if abs(left_wrist.x - right_wrist.x) < 0.1:
                        state['head_status'] = '⚠️ 疑似玩手机'
                        add_distraction('疑似玩手机')
                else:
                    state['head_status'] = '⚠️ 抬头分心'
                    add_distraction('抬头分心')
            else:
                state['head_status'] = '⚠️ 未检测到人'
                add_distraction('离席')

        # ----- 电脑模式 -----
        elif state['mode'] == 'computer':
            title = get_active_window_title()
            state['window_title'] = title
            url = get_browser_url()
            state['browser_url'] = url

            # 优先判断浏览器分心网站
            if url and is_distracting_url(url):
                add_distraction(f'浏览分心网站: {url}')
                state['head_status'] = '⚠️ 浏览分心网站'
            elif result.pose_landmarks:
                state['head_status'] = '💻 专注电脑'
            else:
                state['head_status'] = '⚠️ 离席'
                add_distraction('离席')

        # 每30秒记录活动快照
        if int(time.time()) % 30 == 0:
            record_activity()

        time.sleep(0.3)

    if cap:
        cap.release()

# ============================================================
# 分心管理（3级打断）
# ============================================================
def add_distraction(reason):
    current_time = time.time()
    if state['is_voice_speaking']:
        return
    if current_time - state['last_distract_time'] < 1.0:
        return

    state['distract_count'] += 1
    state['distract_level'] += 1
    state['last_distract_time'] = current_time

    # 3级提示（前端会据此展示）
    if state['distract_level'] == 1:
        print("⚠️ 1级提醒：边框闪烁")
    elif state['distract_level'] == 2:
        print("⚠️ 2级提醒：右下角弹窗")
    elif state['distract_level'] >= 3:
        print("⚠️ 3级提醒：全屏弹窗！")
        state['distract_level'] = 0  # 重置

    # 保存到数据库
    try:
        conn = sqlite3.connect('data.db')
        c = conn.cursor()
        c.execute('INSERT INTO distractions (timestamp, reason) VALUES (?, ?)',
                  (datetime.now().isoformat(), reason))
        conn.commit()
        conn.close()
    except:
        pass

def reset_distract_level():
    state['distract_level'] = 0

# ============================================================
# 活动记录
# ============================================================
def record_activity():
    try:
        conn = sqlite3.connect('data.db')
        c = conn.cursor()
        now = datetime.now()
        is_focus = 1 if (state['is_running'] and 
                         ('专注' in state['head_status'] or '看书' in state['head_status'])) else 0
        c.execute('''INSERT INTO daily_activities 
                     (date, hour, minute, window_title, browser_url, is_focus)
                     VALUES (?, ?, ?, ?, ?, ?)''',
                  (now.date().isoformat(), now.hour, now.minute,
                   state['window_title'], state['browser_url'] or '', is_focus))
        conn.commit()
        conn.close()
    except:
        pass

# ============================================================
# 计时器线程
# ============================================================
def timer_loop():
    last_quarter = 0
    while True:
        if state['is_running'] and not state['is_exempt'] and not state['is_resting']:
            elapsed = (datetime.now() - state['start_time']).total_seconds() / 60
            state['focus_minutes'] = int(elapsed)

            quarter = int(elapsed // FOCUS_DURATION)
            if quarter > last_quarter and quarter > 0:
                last_quarter = quarter
                print(f"🎉 太棒了！已专注 {quarter*FOCUS_DURATION} 分钟！继续加油！")

            if elapsed >= FORCE_REST_INTERVAL and not state['is_resting']:
                print(f"⏰ 连续 {FORCE_REST_INTERVAL} 分钟了！强制休息 {FORCE_REST_DURATION} 分钟！")
                state['is_resting'] = True
                state['rest_start'] = datetime.now()

        if state['is_resting'] and state['rest_start']:
            rest_elapsed = (datetime.now() - state['rest_start']).total_seconds() / 60
            if rest_elapsed >= FORCE_REST_DURATION:
                state['is_resting'] = False
                state['rest_start'] = None
                print("✅ 休息结束，继续学习吧！")

        if int(time.time()) % 60 == 0:
            save_state()

        time.sleep(1)

def save_state():
    try:
        with open('state_backup.json', 'w') as f:
            json.dump({
                'mode': state['mode'],
                'task_name': state['task_name'],
                'category': state['category'],
                'is_running': state['is_running'],
                'focus_minutes': state['focus_minutes'],
                'distract_count': state['distract_count'],
                'start_time': state['start_time'].isoformat() if state['start_time'] else None,
            }, f)
    except:
        pass

def recover_state():
    try:
        if os.path.exists('state_backup.json'):
            with open('state_backup.json', 'r') as f:
                data = json.load(f)
            if data.get('is_running') and data.get('start_time'):
                return data
    except:
        pass
    return None

# ============================================================
# 日程检查
# ============================================================
def check_schedule():
    now = datetime.now()
    current_time = now.strftime('%H:%M')
    current_day = now.weekday()
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    c.execute('''SELECT * FROM schedule 
                 WHERE day_of_week = ? AND start_time <= ? AND end_time > ?''',
              (current_day, current_time, current_time))
    task = c.fetchone()
    conn.close()
    if task:
        return {'task_name': task[4], 'category': task[5]}
    return None

# ============================================================
# 数据蒸馏与复盘
# ============================================================
def generate_daily_digest(date_str=None):
    if not date_str:
        date_str = datetime.now().date().isoformat()
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    c.execute('''SELECT task_name, category, duration_minutes, distract_count 
                 FROM sessions WHERE date(start_time) = ?''', (date_str,))
    sessions = c.fetchall()
    c.execute('''SELECT reason FROM distractions 
                 WHERE date(timestamp) = ? AND is_deleted = 0''', (date_str,))
    distractions = [row[0] for row in c.fetchall()]
    c.execute('''SELECT subject, error_tags FROM error_feedback WHERE date = ?''', (date_str,))
    errors = c.fetchall()
    conn.close()

    total_focus = sum(s[2] for s in sessions)
    total_distract = sum(s[3] for s in sessions)
    category_stats = {}
    for s in sessions:
        cat = s[1]
        if cat not in category_stats:
            category_stats[cat] = {'duration': 0, 'distract': 0}
        category_stats[cat]['duration'] += s[2]
        category_stats[cat]['distract'] += s[3]
    top_task = max(sessions, key=lambda x: x[3]) if sessions else None

    return {
        'date': date_str,
        'total_focus_minutes': total_focus,
        'total_distract_count': total_distract,
        'category_stats': category_stats,
        'top_distract_task': top_task[0] if top_task else None,
        'top_distract_count': top_task[3] if top_task else 0,
        'distraction_reasons': list(set(distractions))[:10],
        'error_feedback': [{'subject': e[0], 'tags': e[1]} for e in errors],
    }

def call_llm(prompt):
    """根据 settings.json 中的配置调用云端或本地模型"""
    if LLM_MODE == 'cloud' and API_KEY:
        try:
            headers = {'Authorization': f'Bearer {API_KEY}', 'Content-Type': 'application/json'}
            data = {
                'model': 'deepseek-chat',
                'messages': [{'role': 'user', 'content': prompt}],
                'max_tokens': 800
            }
            resp = requests.post('https://api.deepseek.com/v1/chat/completions',
                                 headers=headers, json=data, timeout=30)
            return resp.json()['choices'][0]['message']['content']
        except Exception as e:
            return f"⚠️ 云端调用失败: {e}"
    else:
        try:
            resp = requests.post('http://localhost:11434/api/generate',
                                 json={'model': 'qwen2.5:3b', 'prompt': prompt, 'stream': False},
                                 timeout=60)
            return resp.json()['response']
        except Exception as e:
            return f"⚠️ 本地调用失败: {e}，请确认 Ollama 已安装并运行"

def generate_review():
    digest = generate_daily_digest()
    prompt = f"""你是一位严厉又幽默的学习监督员。根据今日数据生成一份日报（300字左右）：

📊 今日数据：
- 总专注时长：{digest['total_focus_minutes']} 分钟
- 总摆烂次数：{digest['total_distract_count']} 次
- 各科时长：{digest['category_stats']}
- 摆烂最多的任务：{digest['top_distract_task']}（摆烂 {digest['top_distract_count']} 次）
- 主要分心原因：{digest['distraction_reasons']}
- 错题反馈：{digest['error_feedback']}

要求：1.今日总结（毒舌但鼓励） 2.明日学习建议（具体） 3.一句激励狠话"""
    return call_llm(prompt)

# ============================================================
# Flask 路由
# ============================================================
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/start', methods=['POST'])
def start_task():
    data = request.json
    state['mode'] = data['mode']
    state['task_name'] = data['task_name']
    state['category'] = data['category']
    state['is_running'] = True
    state['focus_minutes'] = 0
    state['distract_count'] = 0
    state['distract_level'] = 0
    state['start_time'] = datetime.now()
    state['window_title'] = ''
    state['browser_url'] = ''
    state['is_resting'] = False
    state['rest_start'] = None
    state['total_rest_minutes'] = 0

    if data.get('do_not_disturb', True):
        mute_system_volume()
    return jsonify({'status': 'ok'})

@app.route('/end', methods=['POST'])
def end_task():
    if state['is_running']:
        end_time = datetime.now()
        duration = int((end_time - state['start_time']).total_seconds() / 60)
        conn = sqlite3.connect('data.db')
        c = conn.cursor()
        c.execute('''INSERT INTO sessions 
                     (task_name, category, mode, start_time, end_time, 
                      duration_minutes, distract_count, is_completed)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                  (state['task_name'], state['category'], state['mode'],
                   state['start_time'].isoformat(), end_time.isoformat(),
                   duration, state['distract_count'], 1 if duration >= FOCUS_DURATION else 0))
        conn.commit()
        conn.close()
    state['is_running'] = False
    if state['is_muted']:
        unmute_system_volume()
    return jsonify({'status': 'ok'})

@app.route('/status')
def get_status():
    schedule_task = check_schedule()
    return jsonify({
        'is_running': state['is_running'],
        'mode': state['mode'],
        'task_name': state['task_name'],
        'category': state['category'],
        'focus_minutes': state['focus_minutes'],
        'distract_count': int(state['distract_count']),
        'distract_level': state['distract_level'],
        'head_status': state['head_status'],
        'window_title': state['window_title'],
        'browser_url': state['browser_url'] or '',
        'is_exempt': state['is_exempt'],
        'exempt_remaining': max(0, int(state['exempt_until'] - time.time())),
        'is_resting': state['is_resting'],
        'rest_remaining': max(0, int(FORCE_REST_DURATION - (datetime.now() - state['rest_start']).total_seconds()/60)) if state['rest_start'] else 0,
        'is_muted': state['is_muted'],
        'schedule_alert': schedule_task,
        'is_voice_speaking': state['is_voice_speaking'],
    })

@app.route('/exempt', methods=['POST'])
def do_exempt():
    state['is_exempt'] = True
    state['exempt_until'] = time.time() + EXEMPT_DURATION
    return jsonify({'status': 'ok'})

@app.route('/cancel_exempt', methods=['POST'])
def cancel_exempt():
    state['is_exempt'] = False
    return jsonify({'status': 'ok'})

@app.route('/voice_status', methods=['POST'])
def update_voice_status():
    data = request.json
    is_speaking = data.get('is_speaking', False)
    text = data.get('text', '')
    if is_speaking and text:
        for kw in STUDY_KEYWORDS:
            if kw in text:
                state['is_voice_speaking'] = True
                reset_distract_level()
                break
        else:
            state['is_voice_speaking'] = False
    else:
        state['is_voice_speaking'] = False
    return jsonify({'status': 'ok'})

@app.route('/stats')
def get_stats():
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    c.execute('''SELECT category, SUM(duration_minutes) FROM sessions 
                 WHERE datetime(start_time) > datetime('now', '-7 days')
                 GROUP BY category''')
    pie_data = c.fetchall()
    c.execute('''SELECT task_name, SUM(distract_count) as total_distract, COUNT(*) as times
                 FROM sessions GROUP BY task_name ORDER BY total_distract DESC LIMIT 10''')
    rank_data = c.fetchall()
    c.execute('''SELECT date(start_time) as d, strftime('%H:%M', start_time) as st,
                 duration_minutes, distract_count FROM sessions 
                 WHERE datetime(start_time) > datetime('now', '-7 days') ORDER BY start_time''')
    gantt_data = c.fetchall()
    today = datetime.now().date().isoformat()
    c.execute('''SELECT SUM(duration_minutes), SUM(distract_count) 
                 FROM sessions WHERE date(start_time) = ?''', (today,))
    today_stats = c.fetchone()
    conn.close()
    return jsonify({
        'pie': pie_data,
        'rank': rank_data,
        'gantt': gantt_data,
        'today_focus': today_stats[0] or 0,
        'today_distract': today_stats[1] or 0,
    })

@app.route('/distractions')
def get_distractions():
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    c.execute('''SELECT id, timestamp, reason FROM distractions 
                 WHERE is_deleted = 0 ORDER BY timestamp DESC LIMIT 100''')
    data = c.fetchall()
    conn.close()
    return jsonify([{'id': d[0], 'timestamp': d[1], 'reason': d[2]} for d in data])

@app.route('/delete_distraction/<int:distract_id>', methods=['DELETE'])
def delete_distraction(distract_id):
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    c.execute('UPDATE distractions SET is_deleted = 1 WHERE id = ?', (distract_id,))
    conn.commit()
    conn.close()
    if state['distract_count'] > 0:
        state['distract_count'] -= 1
    return jsonify({'status': 'ok'})

@app.route('/error_feedback', methods=['POST'])
def save_error_feedback():
    data = request.json
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    c.execute('''INSERT INTO error_feedback (date, subject, error_tags, notes)
                 VALUES (?, ?, ?, ?)''',
              (datetime.now().date().isoformat(),
               data.get('subject', ''),
               data.get('error_tags', ''),
               data.get('notes', '')))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/review')
def get_review():
    return jsonify({'review': generate_review()})

@app.route('/schedule', methods=['GET', 'POST'])
def manage_schedule():
    if request.method == 'POST':
        data = request.json
        conn = sqlite3.connect('data.db')
        c = conn.cursor()
        c.execute('''INSERT INTO schedule (day_of_week, start_time, end_time, task_name, category)
                     VALUES (?, ?, ?, ?, ?)''',
                  (data['day'], data['start'], data['end'], data['task'], data['category']))
        conn.commit()
        conn.close()
        return jsonify({'status': 'ok'})
    else:
        conn = sqlite3.connect('data.db')
        c = conn.cursor()
        c.execute('SELECT * FROM schedule ORDER BY day_of_week, start_time')
        data = c.fetchall()
        conn.close()
        return jsonify([{'id': d[0], 'day': d[1], 'start': d[2], 'end': d[3],
                         'task': d[4], 'category': d[5]} for d in data])

@app.route('/todos', methods=['GET', 'POST'])
def manage_todos():
    if request.method == 'POST':
        data = request.json
        conn = sqlite3.connect('data.db')
        c = conn.cursor()
        c.execute('''INSERT INTO todos (date, task_name, category)
                     VALUES (?, ?, ?)''',
                  (datetime.now().date().isoformat(), data['task'], data.get('category', '其他')))
        conn.commit()
        conn.close()
        return jsonify({'status': 'ok'})
    else:
        today = datetime.now().date().isoformat()
        conn = sqlite3.connect('data.db')
        c = conn.cursor()
        c.execute('SELECT * FROM todos WHERE date = ? ORDER BY id', (today,))
        data = c.fetchall()
        conn.close()
        return jsonify([{'id': d[0], 'task': d[2], 'category': d[3], 'done': d[4]} for d in data])

@app.route('/todo_done/<int:todo_id>', methods=['POST'])
def todo_done(todo_id):
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    c.execute('UPDATE todos SET is_done = 1 WHERE id = ?', (todo_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/export_data')
def export_data():
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    tables = ['sessions', 'schedule', 'todos', 'distractions', 'daily_activities', 'error_feedback']
    data = {}
    for table in tables:
        c.execute(f'SELECT * FROM {table}')
        data[table] = c.fetchall()
    conn.close()
    return jsonify(data)

@app.route('/clear_data', methods=['POST'])
def clear_data():
    if request.json.get('confirm') != 'yes':
        return jsonify({'status': 'error', 'message': '未确认'})
    conn = sqlite3.connect('data.db')
    c = conn.cursor()
    c.execute('DELETE FROM sessions')
    c.execute('DELETE FROM distractions')
    c.execute('DELETE FROM daily_activities')
    c.execute('DELETE FROM error_feedback')
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/chat', methods=['POST'])
def chat():
    data = request.json
    prompt = data.get('prompt', '')
    mode = data.get('mode', LLM_MODE)  # 前端可临时切换
    # 如果前端指定了模式，临时覆盖，否则用全局配置
    if mode == 'cloud' and API_KEY:
        try:
            headers = {'Authorization': f'Bearer {API_KEY}', 'Content-Type': 'application/json'}
            api_data = {
                'model': 'deepseek-chat',
                'messages': [{'role': 'user', 'content': prompt}],
                'max_tokens': 500
            }
            resp = requests.post('https://api.deepseek.com/v1/chat/completions',
                                 headers=headers, json=api_data, timeout=30)
            reply = resp.json()['choices'][0]['message']['content']
        except Exception as e:
            reply = f'⚠️ 云端调用失败: {e}'
    else:
        try:
            resp = requests.post('http://localhost:11434/api/generate',
                                 json={'model': 'qwen2.5:3b', 'prompt': prompt, 'stream': False},
                                 timeout=60)
            reply = resp.json()['response']
        except Exception as e:
            reply = f'⚠️ 本地调用失败: {e}，请确认 Ollama 已安装并运行'
    return jsonify({'response': reply})

# ============================================================
# 配置 API（GET / POST）
# ============================================================
@app.route('/config', methods=['GET', 'POST'])
def manage_config():
    if request.method == 'POST':
        data = request.json
        # 合并到现有设置（保留未传的字段）
        try:
            with open('settings.json', 'r', encoding='utf-8') as f:
                current = json.load(f)
        except:
            current = DEFAULT_SETTINGS.copy()
        for key, value in data.items():
            current[key] = value
        with open('settings.json', 'w', encoding='utf-8') as f:
            json.dump(current, f, ensure_ascii=False, indent=2)
        # 重新加载全局配置
        global SETTINGS, CAMERA_INDEX, FOCUS_DURATION, FORCE_REST_INTERVAL, FORCE_REST_DURATION, EXEMPT_DURATION, LLM_MODE, API_KEY
        SETTINGS = load_settings()
        CAMERA_INDEX = SETTINGS['camera_index']
        FOCUS_DURATION = SETTINGS['focus_duration_minutes']
        FORCE_REST_INTERVAL = SETTINGS['force_rest_interval_minutes']
        FORCE_REST_DURATION = SETTINGS['force_rest_duration_minutes']
        EXEMPT_DURATION = SETTINGS['exempt_duration_seconds']
        LLM_MODE = SETTINGS['llm_mode']
        API_KEY = SETTINGS['api_key']
        return jsonify({'status': 'ok'})
    else:
        try:
            with open('settings.json', 'r', encoding='utf-8') as f:
                return jsonify(json.load(f))
        except:
            return jsonify(DEFAULT_SETTINGS)

# ============================================================
# 更新设置（前端专用，可单独更新部分字段）
# ============================================================
@app.route('/update_settings', methods=['POST'])
def update_settings():
    data = request.json
    try:
        with open('settings.json', 'r', encoding='utf-8') as f:
            settings = json.load(f)
    except:
        settings = DEFAULT_SETTINGS.copy()
    
    for key, value in data.items():
        if key in settings:
            settings[key] = value
    
    with open('settings.json', 'w', encoding='utf-8') as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)
    
    # 重新加载全局配置
    global SETTINGS, FOCUS_DURATION, FORCE_REST_INTERVAL, FORCE_REST_DURATION, EXEMPT_DURATION, CAMERA_INDEX
    SETTINGS = load_settings()
    FOCUS_DURATION = SETTINGS['focus_duration_minutes']
    FORCE_REST_INTERVAL = SETTINGS['force_rest_interval_minutes']
    FORCE_REST_DURATION = SETTINGS['force_rest_duration_minutes']
    EXEMPT_DURATION = SETTINGS['exempt_duration_seconds']
    CAMERA_INDEX = SETTINGS['camera_index']
    
    return jsonify({'status': 'ok', 'message': '配置已更新'})

# ============================================================
# 启动线程和热键
# ============================================================
threading.Thread(target=detect_loop, daemon=True).start()
threading.Thread(target=timer_loop, daemon=True).start()

def on_hotkey():
    state['is_exempt'] = True
    state['exempt_until'] = time.time() + EXEMPT_DURATION
    print(f"🧘 已进入沉思豁免模式，{EXEMPT_DURATION}秒")

try:
    keyboard.add_hotkey('f9', on_hotkey)
except:
    print("⚠️ 热键注册失败，请以管理员身份运行")

# ============================================================
# 主入口
# ============================================================
if __name__ == '__main__':
    recovered = recover_state()
    if recovered:
        print(f"🔄 检测到未完成的任务: {recovered['task_name']}")
        print(f"   专注 {recovered['focus_minutes']} 分钟，摆烂 {recovered['distract_count']} 次")

    print("\n🚀 赛博学习管家已启动！")
    print(f"   访问 http://127.0.0.1:5000")
    print(f"   按 F9 进入沉思豁免 ({EXEMPT_DURATION}秒)")
    print("   ⚠️ 建议以管理员身份运行以启用热键")
    print("   📁 配置请编辑 settings.json\n")

    app.run(debug=True, host='127.0.0.1', port=5000)