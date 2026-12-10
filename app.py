"""
🔬 Science Made Simple
Explain • Visualize (diagrams + interactive 3D) • Quiz (MCQ / flashcards) • Track progress

Run:  streamlit run app.py
"""

import hashlib
import hmac
import html
import itertools
import json
import math
import os
import random
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

st.set_page_config(page_title="Science Made Simple", page_icon="🔬", layout="wide")

# ════════════════════════════════════════════════════════════════════
# Config
# ════════════════════════════════════════════════════════════════════
MODEL_NAME = "openai/gpt-oss-120b"
MAX_USERS = 10          # only 10 learner accounts allowed
IDLE_CAP = 300          # seconds; gaps longer than this are not counted as "time in app"
DB_PATH = os.getenv("SMS_DB_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "science_simple.db"
)

AVATARS = ["🦊", "🐼", "🦉", "🐙", "🦄", "🐸", "🚀", "🤖", "🧑‍🔬", "🌟"]

LEVELS = {
    "Kid (8-10)": "a curious 9-year-old. Use very simple words, fun comparisons and short sentences.",
    "Teen (13-16)": "a high-school student. Use clear language and briefly define key terms.",
    "Adult beginner": "an adult with no science background. Be clear and friendly, avoid jargon.",
    "Advanced": "someone with a science background. Be precise and include deeper detail.",
}

CHIPS = [
    ("🌋 Volcanoes", "How do volcanoes erupt?"),
    ("⚡ Electricity", "How does electricity work?"),
    ("🧬 DNA", "What is DNA and how does it work?"),
    ("🕳️ Black holes", "How do black holes form?"),
    ("🌈 Rainbows", "How are rainbows formed?"),
]

# ════════════════════════════════════════════════════════════════════
# Styling
# ════════════════════════════════════════════════════════════════════
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, button, input, textarea { font-family: 'Poppins', sans-serif !important; }
#MainMenu, footer { visibility: hidden; }
.block-container { padding-top: 1.4rem; max-width: 1200px; }

.hero { background: linear-gradient(135deg,#6a11cb 0%,#2575fc 55%,#00c6ff 100%);
        border-radius: 22px; padding: 26px 32px; color: #fff; margin-bottom: 18px;
        box-shadow: 0 10px 30px rgba(37,117,252,.35); }
.hero.big { padding: 46px 32px; text-align: center; }
.hero-title { font-size: 2.1rem; font-weight: 700; line-height: 1.2; }
.hero.big .hero-title { font-size: 3rem; }
.hero-sub { opacity: .92; margin-top: 6px; font-size: 1.05rem; }

.stButton > button, .stFormSubmitButton > button, [data-testid="stFormSubmitButton"] > button {
    width: 100%; border: 0; border-radius: 12px; font-weight: 600; color: #fff;
    background: linear-gradient(90deg,#6a11cb,#2575fc); padding: .55rem 1rem;
    transition: transform .15s ease, box-shadow .15s ease; }
.stButton > button:hover, .stFormSubmitButton > button:hover {
    transform: translateY(-2px); box-shadow: 0 8px 18px rgba(37,117,252,.4); color: #fff; }

.stTabs [data-baseweb="tab-list"] { gap: 6px; }
.stTabs [data-baseweb="tab"] { font-weight: 600; font-size: 1.02rem; border-radius: 10px 10px 0 0; padding: 8px 18px; }

div[data-testid="stMetric"] { background: rgba(120,120,255,.09); border: 1px solid rgba(120,120,255,.28);
    padding: 14px 16px; border-radius: 16px; }
div[data-testid="stForm"] { border-radius: 16px; border: 1px solid rgba(120,120,255,.28); }

.user-pill { display:flex; align-items:center; gap:12px; padding:12px 14px; border-radius:16px;
             background: rgba(120,120,255,.12); margin-bottom: 10px; }
.user-pill .av { font-size: 2rem; }

.score-card { background: linear-gradient(135deg,#11998e,#38ef7d); color:#fff; border-radius:22px;
              padding: 26px; text-align:center; margin: 8px 0 18px; box-shadow: 0 10px 26px rgba(17,153,142,.35); }
.score-card .big { font-size: 3.2rem; font-weight: 700; line-height: 1.1; }

.flashcard { min-height: 240px; border-radius: 24px; padding: 28px; display:flex; flex-direction:column;
             align-items:center; justify-content:center; text-align:center; color:#fff;
             box-shadow: 0 12px 30px rgba(0,0,0,.25); margin-bottom: 14px; animation: pop .35s ease; }
.flashcard.front { background: linear-gradient(135deg,#7f5af0,#2cb1ff); }
.flashcard.back  { background: linear-gradient(135deg,#11998e,#38ef7d); }
.flashcard .tag { font-size:.75rem; letter-spacing:.25em; opacity:.85; margin-bottom:12px; }
.flashcard .txt { font-size:1.45rem; font-weight:600; line-height:1.45; }
@keyframes pop { from { transform: scale(.96); opacity:.35 } to { transform: scale(1); opacity:1 } }
</style>
"""

# ════════════════════════════════════════════════════════════════════
# Database (SQLite) – users + quiz history
# ════════════════════════════════════════════════════════════════════
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def db_exec(sql, params=(), fetch=False):
    with closing(db()) as conn:
        cur = conn.execute(sql, params)
        rows = cur.fetchall() if fetch else None
        conn.commit()
    return rows


def init_db():
    with closing(db()) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE COLLATE NOCASE NOT NULL,
                avatar TEXT NOT NULL,
                salt TEXT NOT NULL,
                pw_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_login TEXT,
                login_count INTEGER NOT NULL DEFAULT 0,
                app_seconds REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                topic TEXT NOT NULL,
                mode TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                score INTEGER NOT NULL,
                total INTEGER NOT NULL,
                duration_sec REAL NOT NULL,
                taken_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            """
        )
        conn.commit()


def hash_pw(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 150_000).hex()


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def register_user(username, password, avatar):
    username = username.strip()
    count = db_exec("SELECT COUNT(*) AS c FROM users", fetch=True)[0]["c"]
    if count >= MAX_USERS:
        return False, f"All {MAX_USERS} learner seats are taken."
    if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", username):
        return False, "Username must be 3-20 characters: letters, numbers or underscore."
    if len(password) < 6:
        return False, "Password must be at least 6 characters."
    salt = os.urandom(16)
    try:
        db_exec(
            "INSERT INTO users (username, avatar, salt, pw_hash, created_at) VALUES (?,?,?,?,?)",
            (username, avatar, salt.hex(), hash_pw(password, salt), now_iso()),
        )
    except sqlite3.IntegrityError:
        return False, "That username is already taken."
    return True, "Account created!"


def authenticate(username, password):
    rows = db_exec("SELECT * FROM users WHERE username=?", (username.strip(),), fetch=True)
    if not rows:
        return None
    r = rows[0]
    good = hmac.compare_digest(hash_pw(password, bytes.fromhex(r["salt"])), r["pw_hash"])
    return r if good else None


def start_session(row):
    st.session_state.user = {"id": row["id"], "username": row["username"], "avatar": row["avatar"]}
    st.session_state.last_tick = time.time()
    db_exec("UPDATE users SET last_login=?, login_count=login_count+1 WHERE id=?", (now_iso(), row["id"]))


def tick():
    """Add the time since the last interaction to the user's 'time in app' (idle gaps ignored)."""
    now = time.time()
    last = st.session_state.get("last_tick", now)
    delta = now - last
    if 0 < delta <= IDLE_CAP:
        db_exec("UPDATE users SET app_seconds=app_seconds+? WHERE id=?", (delta, st.session_state.user["id"]))
    st.session_state.last_tick = now


def save_attempt(topic, mode, difficulty, score, total, duration):
    db_exec(
        "INSERT INTO quiz_attempts (user_id, topic, mode, difficulty, score, total, duration_sec, taken_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (st.session_state.user["id"], topic, mode, difficulty, score, total, duration, now_iso()),
    )


def fmt_time(sec):
    sec = int(sec or 0)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


# ════════════════════════════════════════════════════════════════════
# Groq helpers
# ════════════════════════════════════════════════════════════════════
def server_key():
    key = os.getenv("GROQ_API_KEY", "")
    if not key:
        try:
            key = st.secrets.get("GROQ_API_KEY", "")
        except Exception:
            key = ""
    return key


def get_api_key():
    return server_key() or st.session_state.get("api_key", "")


@st.cache_resource
def get_client(key):
    return Groq(api_key=key)


def _client():
    key = get_api_key()
    if not key:
        raise RuntimeError("Add your Groq API key in the sidebar (free at console.groq.com/keys).")
    return get_client(key)


def llm_text_stream(system, user, max_tokens=2200):
    stream = _client().chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.6,
        max_tokens=max_tokens,
        stream=True,
    )
    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content


def llm_json(system, user, max_tokens=3500):
    """Ask for JSON and parse it. Returns a dict, or None if the reply wasn't valid JSON."""
    client = _client()
    kwargs = dict(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": system + " Respond with a single valid JSON object only, no markdown."},
            {"role": "user", "content": user},
        ],
        temperature=0.4,
        max_tokens=max_tokens,
    )
    for _ in range(2):
        try:
            resp = client.chat.completions.create(**kwargs, extra_body={"reasoning_effort": "low"})
        except Exception:
            resp = client.chat.completions.create(**kwargs)
        raw = resp.choices[0].message.content or ""
        try:
            return json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        except ValueError:
            continue
    return None


# ════════════════════════════════════════════════════════════════════
# AI content builders: lesson, diagram, 3D scene, quizzes
# ════════════════════════════════════════════════════════════════════
def explain_system(level):
    return (
        "You are 'Science Made Simple', a warm, accurate and enthusiastic science teacher. "
        f"Your audience is {LEVELS[level]} "
        "Answer in Markdown using exactly these sections: "
        "'## 🌟 The Big Idea', '## 🔍 How It Works', '## 🌍 Where You See It', "
        "'## 🧪 Try It Yourself' (a safe at-home experiment or thought experiment), '## 💡 Did You Know?'. "
        "Bold key terms. Keep it under 350 words. If the topic is not about science, "
        "politely steer the user back to science."
    )


def make_diagram(topic):
    data = llm_json(
        "You make concept maps for science students. Schema: "
        '{"nodes":[{"id":"a","label":"short label (max 5 words)","group":0}],'
        '"edges":[{"from":"a","to":"b","label":"optional 1-3 words"}]}. '
        "Use 5-12 nodes, group is an integer 0-4 used for colour (e.g. causes vs effects). "
        "Show the key process, cause-and-effect chain or relationships of the topic.",
        f"Topic: {topic}",
        max_tokens=2500,
    )
    return build_dot(data)


def build_dot(data):
    if not isinstance(data, dict) or not isinstance(data.get("nodes"), list):
        return None
    palette = ["#c7d2fe", "#bbf7d0", "#fde68a", "#fecaca", "#bae6fd"]
    clean = lambda s: str(s).replace('"', "'").replace("\\", "").replace("\n", " ")[:60]
    ids, lines = {}, [
        "digraph G {",
        "rankdir=LR; bgcolor=transparent; nodesep=0.35; ranksep=0.55;",
        'node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=12, '
        'color="#6366f1", penwidth=1.4, fontcolor="#111827", margin="0.15,0.08"];',
        'edge [color="#818cf8", fontname="Helvetica", fontsize=10, fontcolor="#8b8fa3", penwidth=1.3];',
    ]
    for i, n in enumerate(data["nodes"][:14]):
        if not isinstance(n, dict) or "id" not in n:
            continue
        nid = f"n{i}"
        ids[str(n["id"])] = nid
        try:
            g = int(n.get("group", 0)) % len(palette)
        except (TypeError, ValueError):
            g = 0
        lines.append(f'{nid} [label="{clean(n.get("label", n["id"]))}", fillcolor="{palette[g]}"];')
    if len(ids) < 2:
        return None
    for e in data.get("edges", [])[:30]:
        if isinstance(e, dict) and str(e.get("from")) in ids and str(e.get("to")) in ids:
            lab = clean(e.get("label", ""))
            lines.append(f'{ids[str(e["from"])]} -> {ids[str(e["to"])]} [label="{lab}"];')
    lines.append("}")
    return "\n".join(lines)


SCENE_SYSTEM = (
    "You design simple, accurate 3D teaching models for a web viewer built from primitive shapes. "
    'Return JSON: {"title":str,"description":"1-2 sentences","camera":number(8-40 distance),'
    '"autorotate":number(0-1),"objects":[{"id":str,"shape":"sphere|box|cylinder|cone|torus",'
    '"color":"#rrggbb","size":number(0.2-3),"position":[x,y,z](each -10..10),"label":"short",'
    '"info":"1-2 sentence explanation shown when clicked","glow":0-1 optional,"opacity":0.2-1 optional,'
    '"spin":rad/sec optional,"orbit":{"around":id or null,"radius":number,"speed":rad/sec,'
    '"tilt":radians,"phase":radians,"path":true} optional}],'
    '"links":[{"from":id,"to":id,"color":"#rrggbb","width":0.05-0.2}]}. '
    "Use 6-30 objects. Give every object a label and info. Use orbit for anything that moves around "
    "something else (an orbiting object ignores its position). Use links for bonds, pipes or flows. "
    "For abstract topics build an accurate metaphorical model (e.g. Earth's layers as nested translucent spheres)."
)


def make_scene(topic):
    return sanitize_scene(llm_json(SCENE_SYSTEM, f"Build an interactive 3D model that explains: {topic}", max_tokens=4500))


def clean_mcq(data, n):
    out = []
    for q in ((data or {}).get("questions") or [])[:n]:
        try:
            opts = [str(o) for o in q["options"]][:4]
            ai = int(q["answer_index"])
            if len(opts) < 2 or not 0 <= ai < len(opts):
                continue
            correct = opts[ai]
            random.shuffle(opts)
            out.append({
                "question": str(q["question"]),
                "options": opts,
                "answer": opts.index(correct),
                "explanation": str(q.get("explanation", "")),
            })
        except (KeyError, ValueError, TypeError):
            continue
    return out


def clean_cards(data, n):
    out = []
    for c in ((data or {}).get("cards") or [])[:n]:
        if isinstance(c, dict) and c.get("front") and c.get("back"):
            out.append({"front": str(c["front"]), "back": str(c["back"])})
    return out


def make_quiz(topic, mode, difficulty, n):
    if mode == "MCQ":
        data = llm_json(
            "You write accurate multiple-choice science quizzes. Schema: "
            '{"questions":[{"question":str,"options":[4 strings],"answer_index":0-3,"explanation":"1-2 sentences"}]}. '
            "Exactly one option is correct; distractors must be plausible.",
            f"Topic: {topic}. Difficulty: {difficulty}. Number of questions: {n}.",
            max_tokens=3500,
        )
        return clean_mcq(data, n)
    data = llm_json(
        "You write concise science flashcards. Schema: "
        '{"cards":[{"front":"a question or term","back":"a short, clear answer"}]}.',
        f"Topic: {topic}. Difficulty: {difficulty}. Number of cards: {n}.",
        max_tokens=3000,
    )
    return clean_cards(data, n)


# ════════════════════════════════════════════════════════════════════
# 3D scenes (three.js viewer) – sanitizer + built-in models
# ════════════════════════════════════════════════════════════════════
SHAPES = {"sphere", "box", "cylinder", "cone", "torus"}


def num(v, default, lo, hi):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if math.isnan(x) or math.isinf(x):
        return default
    return max(lo, min(hi, x))


def vec3(v, lo=-12, hi=12):
    if isinstance(v, (list, tuple)) and len(v) == 3:
        return [num(x, 0, lo, hi) for x in v]
    return [0, 0, 0]


def hexcolor(v, default="#8899ff"):
    return v if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) else default


def sanitize_scene(s):
    """Validate/clean a scene dict (from the LLM or built-in) so the viewer can't break."""
    if not isinstance(s, dict) or not isinstance(s.get("objects"), list):
        return None
    objects, ids = [], set()
    for i, o in enumerate(s["objects"][:60]):
        if not isinstance(o, dict):
            continue
        oid = str(o.get("id") or f"obj{i}")
        if oid in ids:
            oid = f"{oid}_{i}"
        ids.add(oid)
        obj = {
            "id": oid,
            "shape": o.get("shape") if o.get("shape") in SHAPES else "sphere",
            "color": hexcolor(o.get("color")),
            "size": num(o.get("size"), 0.6, 0.05, 4),
            "position": vec3(o.get("position")),
            "label": str(o.get("label") or "")[:40],
            "info": str(o.get("info") or "")[:300],
            "opacity": num(o.get("opacity"), 1, 0.1, 1),
            "glow": num(o.get("glow"), 0, 0, 1),
            "spin": num(o.get("spin"), 0, -6, 6),
        }
        if isinstance(o.get("rotation"), (list, tuple)) and len(o["rotation"]) == 3:
            obj["rotation"] = [num(x, 0, -7, 7) for x in o["rotation"]]
        if isinstance(o.get("scale"), (list, tuple)) and len(o["scale"]) == 3:
            obj["scale"] = [num(x, 1, 0.05, 6) for x in o["scale"]]
        if isinstance(o.get("orbit"), dict):
            ob = o["orbit"]
            obj["orbit"] = {
                "around": str(ob["around"]) if ob.get("around") else None,
                "radius": num(ob.get("radius"), 3, 0, 25),
                "speed": num(ob.get("speed"), 1, -6, 6),
                "tilt": num(ob.get("tilt"), 0, -1.6, 1.6),
                "phase": num(ob.get("phase"), 0, -7, 7),
                "path": bool(ob.get("path", True)),
            }
        objects.append(obj)
    if not objects:
        return None
    for obj in objects:
        orb = obj.get("orbit")
        if orb and (orb["around"] not in ids or orb["around"] == obj["id"]):
            orb["around"] = None
    links = []
    for l in (s.get("links") or [])[:150]:
        if isinstance(l, dict) and str(l.get("from")) in ids and str(l.get("to")) in ids:
            links.append({
                "from": str(l["from"]), "to": str(l["to"]),
                "color": hexcolor(l.get("color"), "#d1d5db"),
                "width": num(l.get("width"), 0.08, 0.03, 0.3),
            })
    return {
        "title": str(s.get("title") or "3D model")[:80],
        "description": str(s.get("description") or "")[:400],
        "camera": num(s.get("camera"), 16, 5, 70),
        "autorotate": num(s.get("autorotate"), 0, 0, 2),
        "tilt": num(s.get("tilt"), 0.2, -1.2, 1.2),
        "objects": objects,
        "links": links,
    }


def scene_atom():
    objs = []
    n = 12  # 6 protons + 6 neutrons (carbon-12)
    for i in range(n):
        y = 1 - (i / (n - 1)) * 2
        r = math.sqrt(1 - y * y)
        th = i * 2.399963
        proton = i % 2 == 0
        objs.append({
            "id": f"n{i}", "size": 0.38, "position": [0.55 * r * math.cos(th), 0.55 * y, 0.55 * r * math.sin(th)],
            "color": "#ff4d4d" if proton else "#aab2bf", "label": "Nucleus" if i == 0 else "",
            "info": "Proton: positively charged. The number of protons defines the element (carbon has 6)."
            if proton else "Neutron: no charge. Adds mass and helps hold the nucleus together.",
        })
    shells = [(2.8, 0.5, [0, math.pi], 1.7), (4.6, -0.7, [0, math.pi / 2, math.pi, 3 * math.pi / 2], 1.0)]
    for si, (r, tilt, phases, spd) in enumerate(shells):
        for k, ph in enumerate(phases):
            objs.append({
                "id": f"e{si}_{k}", "size": 0.22, "color": "#4dc3ff", "glow": 0.6,
                "label": f"e⁻ (shell {si + 1})" if k == 0 else "",
                "info": "Electron: tiny and negatively charged. Electrons fill shells around the nucleus — "
                        "2 in the first shell, up to 8 in the second.",
                "orbit": {"around": None, "radius": r, "speed": spd, "tilt": tilt, "phase": ph, "path": k == 0},
            })
    return {"title": "Carbon atom (Bohr model)",
            "description": "6 protons and 6 neutrons in the nucleus, with 6 electrons orbiting in two shells.",
            "camera": 14, "autorotate": 0.15, "tilt": 0.3, "objects": objs}


def scene_solar():
    planets = [
        ("mercury", "Mercury", "#b8b8b8", 0.28, 4.0, 2.4, "Closest to the Sun. One year lasts only 88 Earth days."),
        ("venus", "Venus", "#e8c07d", 0.45, 5.6, 1.8, "The hottest planet, thanks to a thick CO₂ atmosphere."),
        ("earth", "Earth", "#4f9dff", 0.48, 7.4, 1.3, "Our home — the only known planet with life."),
        ("mars", "Mars", "#e2653d", 0.36, 9.2, 1.0, "The Red Planet, coloured by iron oxide (rust)."),
        ("jupiter", "Jupiter", "#d9a066", 1.1, 12.2, 0.55, "The biggest planet — over 1,300 Earths could fit inside."),
        ("saturn", "Saturn", "#e6d28a", 0.9, 15.4, 0.4, "Famous for rings made of ice and rock."),
    ]
    objs = [{"id": "sun", "size": 1.7, "color": "#ffcc33", "glow": 0.9, "label": "Sun",
             "info": "A star: a giant ball of hot gas, fusing hydrogen into helium and giving us light and heat."}]
    for i, (pid, name, col, size, rad, spd, info) in enumerate(planets):
        objs.append({"id": pid, "size": size, "color": col, "label": name, "info": info, "spin": 1.0,
                     "orbit": {"around": None, "radius": rad, "speed": spd, "tilt": 0.04 * i, "phase": i * 1.1, "path": True}})
    objs.append({"id": "moon", "size": 0.13, "color": "#d0d0d0", "label": "Moon",
                 "info": "Earth's only natural satellite. It takes about 27 days to orbit us.",
                 "orbit": {"around": "earth", "radius": 0.95, "speed": 4.0, "tilt": 0.4, "phase": 0, "path": True}})
    objs.append({"id": "rings", "shape": "torus", "size": 1.25, "color": "#cdb97a", "opacity": 0.75,
                 "scale": [1, 1, 0.12], "rotation": [1.35, 0.2, 0], "label": "", "info": "Saturn's rings.",
                 "orbit": {"around": "saturn", "radius": 0, "speed": 0, "tilt": 0, "phase": 0, "path": False}})
    return {"title": "The Solar System (not to scale)",
            "description": "Planets orbit the Sun at different speeds — inner planets move fastest.",
            "camera": 30, "tilt": 0.55, "objects": objs}


def scene_water():
    L, h = 2.0, math.radians(52.25)
    hx, hy = L * math.sin(h), -L * math.cos(h)
    objs = [
        {"id": "o", "size": 1.0, "color": "#ef4444", "label": "Oxygen (δ−)",
         "info": "Oxygen pulls electrons harder than hydrogen, so it carries a slight negative charge."},
        {"id": "h1", "size": 0.6, "color": "#f8fafc", "position": [hx, hy, 0], "label": "Hydrogen (δ+)",
         "info": "Hydrogen has a slight positive charge. This makes water a polar molecule."},
        {"id": "h2", "size": 0.6, "color": "#f8fafc", "position": [-hx, hy, 0], "label": "Hydrogen (δ+)",
         "info": "The H–O–H bond angle is about 104.5°, giving water its bent shape."},
    ]
    links = [{"from": "o", "to": "h1", "width": 0.14, "color": "#e5e7eb"},
             {"from": "o", "to": "h2", "width": 0.14, "color": "#e5e7eb"}]
    return {"title": "Water molecule (H₂O)",
            "description": "A bent, polar molecule — the reason water sticks together and dissolves so many things.",
            "camera": 8, "autorotate": 0.4, "tilt": 0.15, "objects": objs, "links": links}


def scene_dna():
    bases = "ATGCCGTAATGCGATCGTAC"
    comp = {"A": "T", "T": "A", "G": "C", "C": "G"}
    col = {"A": "#4ade80", "T": "#f87171", "G": "#facc15", "C": "#60a5fa"}
    objs, links = [], []
    for i, b in enumerate(bases):
        th, y = i * 0.62, (i - len(bases) / 2) * 0.55
        for side, base, ang in (("a", b, th), ("b", comp[b], th + math.pi)):
            objs.append({
                "id": f"{side}{i}", "size": 0.3, "color": col[base],
                "position": [2 * math.cos(ang), y, 2 * math.sin(ang)],
                "label": "Base pair" if (side, i) == ("a", 0) else "",
                "info": f"Base {base} always pairs with {comp[base]} (A–T and G–C) via hydrogen bonds.",
            })
        links.append({"from": f"a{i}", "to": f"b{i}", "color": "#e5e7eb", "width": 0.06})
        if i:
            links.append({"from": f"a{i-1}", "to": f"a{i}", "color": "#a78bfa", "width": 0.09})
            links.append({"from": f"b{i-1}", "to": f"b{i}", "color": "#a78bfa", "width": 0.09})
    return {"title": "DNA double helix",
            "description": "Two sugar–phosphate backbones (purple) twisted around paired bases: A–T and G–C.",
            "camera": 17, "autorotate": 0.45, "tilt": 0, "objects": objs, "links": links}


def scene_salt():
    objs, links = [], []
    for x in range(3):
        for y in range(3):
            for z in range(3):
                na = (x + y + z) % 2 == 0
                objs.append({
                    "id": f"p{x}{y}{z}", "size": 0.55 if na else 0.85,
                    "color": "#a855f7" if na else "#22c55e",
                    "position": [(x - 1) * 2.2, (y - 1) * 2.2, (z - 1) * 2.2],
                    "label": ("Na⁺" if (x, y, z) == (0, 0, 0) else "Cl⁻" if (x, y, z) == (1, 0, 0) else ""),
                    "info": "Sodium ion (Na⁺): lost one electron." if na else "Chloride ion (Cl⁻): gained one electron.",
                    "opacity": 0.95,
                })
                for dx, dy, dz in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
                    if x + dx < 3 and y + dy < 3 and z + dz < 3:
                        links.append({"from": f"p{x}{y}{z}", "to": f"p{x+dx}{y+dy}{z+dz}",
                                      "color": "#9ca3af", "width": 0.06})
    return {"title": "Salt crystal (NaCl lattice)",
            "description": "Sodium and chloride ions alternate in a repeating cubic pattern held by ionic bonds.",
            "camera": 14, "autorotate": 0.35, "tilt": 0.35, "objects": objs, "links": links}


BUILTIN_SCENES = {
    "⚛️ Carbon atom": scene_atom,
    "🪐 Solar system": scene_solar,
    "💧 Water molecule": scene_water,
    "🧬 DNA double helix": scene_dna,
    "🧂 Salt crystal": scene_salt,
}

THREE_HTML = """
<style>
 html,body{margin:0;padding:0;background:transparent;font-family:'Segoe UI',Arial,sans-serif;}
 #wrap{position:relative;width:100%;height:520px;border-radius:18px;overflow:hidden;cursor:grab;touch-action:none;
       background:radial-gradient(circle at 25% 20%,#223a8f 0%,#0b1030 70%);}
 canvas{display:block;}
 .lbl{position:absolute;color:#fff;font-size:12px;font-weight:600;white-space:nowrap;pointer-events:none;
      text-shadow:0 0 4px #000,0 0 8px #000;transform:translate(-50%,-135%);}
 #title{position:absolute;top:12px;left:16px;color:#fff;font-weight:700;font-size:18px;text-shadow:0 0 8px #000;pointer-events:none;}
 #hint{position:absolute;bottom:10px;left:16px;color:#cfd8ff;font-size:12px;opacity:.85;pointer-events:none;}
 #info{position:absolute;right:12px;bottom:12px;max-width:44%;background:rgba(10,14,40,.88);color:#fff;
       border:1px solid rgba(255,255,255,.25);border-radius:12px;padding:10px 12px;font-size:13px;display:none;line-height:1.4;}
 #ctrl{position:absolute;top:10px;right:12px;display:flex;gap:6px;}
 #ctrl button{background:rgba(255,255,255,.16);color:#fff;border:1px solid rgba(255,255,255,.3);
              border-radius:10px;padding:5px 10px;cursor:pointer;font-size:12px;}
 #ctrl button:hover{background:rgba(255,255,255,.3);}
</style>
<div id="wrap">
  <div id="title"></div>
  <div id="ctrl"><button id="bPause">⏸ Pause</button><button id="bSpin">🔄 Auto-rotate</button><button id="bReset">🎯 Reset</button></div>
  <div id="hint">🖱️ Drag to rotate · Scroll to zoom · Click an object to learn about it</div>
  <div id="info"></div>
</div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
const S = __SCENE__;
const wrap = document.getElementById('wrap');
document.getElementById('title').textContent = S.title || '';
const W = () => wrap.clientWidth, H = () => wrap.clientHeight;
function esc(s){ const d = document.createElement('div'); d.textContent = s; return d.innerHTML; }

let renderer;
try {
  renderer = new THREE.WebGLRenderer({antialias: true, alpha: true});
} catch (e) {
  wrap.innerHTML = '<div style="color:#fff;padding:24px">⚠️ Your browser could not start WebGL, so the 3D view is unavailable.</div>';
  throw e;
}
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.setSize(W(), H());
wrap.insertBefore(renderer.domElement, wrap.firstChild);
const el = renderer.domElement;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(50, W() / H(), 0.1, 600);
camera.position.set(0, 0, S.camera);
scene.add(new THREE.AmbientLight(0xffffff, 0.55));
const light = new THREE.PointLight(0xffffff, 1.1); light.position.set(12, 14, 16); scene.add(light);

// starfield
const sp = [];
for (let i = 0; i < 350; i++) sp.push((Math.random()-.5)*220, (Math.random()-.5)*220, (Math.random()-.5)*220);
const sg = new THREE.BufferGeometry(); sg.setAttribute('position', new THREE.Float32BufferAttribute(sp, 3));
scene.add(new THREE.Points(sg, new THREE.PointsMaterial({color: 0xffffff, size: 0.6})));

const root = new THREE.Group(); root.rotation.x = S.tilt; scene.add(root);
const byId = {}, meshes = [];

function geom(o){
  const s = o.size;
  switch (o.shape) {
    case 'box': return new THREE.BoxGeometry(s*1.6, s*1.6, s*1.6);
    case 'cylinder': return new THREE.CylinderGeometry(s*.6, s*.6, s*2, 32);
    case 'cone': return new THREE.ConeGeometry(s, s*2, 32);
    case 'torus': return new THREE.TorusGeometry(s, s*.3, 20, 64);
    default: return new THREE.SphereGeometry(s, 40, 40);
  }
}

S.objects.forEach(o => {
  const mat = new THREE.MeshStandardMaterial({
    color: o.color, roughness: .45, metalness: .15, transparent: o.opacity < 1, opacity: o.opacity,
    emissive: new THREE.Color(o.color), emissiveIntensity: o.glow
  });
  const m = new THREE.Mesh(geom(o), mat);
  if (o.rotation) m.rotation.set(o.rotation[0], o.rotation[1], o.rotation[2]);
  if (o.scale) m.scale.set(o.scale[0], o.scale[1], o.scale[2]);
  m.userData = o; o.mesh = m; byId[o.id] = o; meshes.push(m); root.add(m);
  if (o.label) {
    const d = document.createElement('div'); d.className = 'lbl'; d.textContent = o.label;
    wrap.appendChild(d); o.lbl = d;
  }
  if (o.orbit && o.orbit.path && o.orbit.radius > 0) {
    const pts = [];
    for (let i = 0; i <= 96; i++) { const a = i / 96 * Math.PI * 2; pts.push(new THREE.Vector3(Math.cos(a)*o.orbit.radius, 0, Math.sin(a)*o.orbit.radius)); }
    const ring = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineBasicMaterial({color: 0xffffff, transparent: true, opacity: .25}));
    ring.rotation.x = o.orbit.tilt; root.add(ring); o.ring = ring;
  }
});

const links = (S.links || []).filter(l => byId[l.from] && byId[l.to]).map(l => {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(l.width, l.width, 1, 10),
                           new THREE.MeshStandardMaterial({color: l.color, roughness: .5}));
  root.add(m); return {l, m};
});
const UP = new THREE.Vector3(0, 1, 0);

function getPos(o, t, depth) {
  depth = depth || 0;
  if (o.orbit) {
    const c = (o.orbit.around && byId[o.orbit.around] && depth < 5) ? getPos(byId[o.orbit.around], t, depth + 1) : [0, 0, 0];
    const a = o.orbit.phase + t * o.orbit.speed, r = o.orbit.radius, z0 = r * Math.sin(a);
    return [c[0] + r * Math.cos(a), c[1] - z0 * Math.sin(o.orbit.tilt), c[2] + z0 * Math.cos(o.orbit.tilt)];
  }
  return o.position;
}

function update(t, dt) {
  S.objects.forEach(o => {
    const p = getPos(o, t); o.mesh.position.set(p[0], p[1], p[2]);
    if (o.spin) o.mesh.rotation.y += o.spin * dt;
    if (o.ring) {
      const c = (o.orbit.around && byId[o.orbit.around]) ? getPos(byId[o.orbit.around], t) : [0, 0, 0];
      o.ring.position.set(c[0], c[1], c[2]);
    }
  });
  links.forEach(({l, m}) => {
    const a = byId[l.from].mesh.position, b = byId[l.to].mesh.position;
    const d = new THREE.Vector3().subVectors(b, a), len = d.length();
    m.position.copy(a).addScaledVector(d, .5); m.scale.set(1, Math.max(len, 0.0001), 1);
    if (len > 0) m.quaternion.setFromUnitVectors(UP, d.normalize());
  });
}

// controls
let paused = false, t = 0, last = performance.now(), auto = S.autorotate, dragging = false, moved = 0, px = 0, py = 0;
el.addEventListener('pointerdown', e => { dragging = true; moved = 0; px = e.clientX; py = e.clientY; el.setPointerCapture(e.pointerId); wrap.style.cursor = 'grabbing'; });
el.addEventListener('pointermove', e => {
  if (!dragging) return;
  const dx = e.clientX - px, dy = e.clientY - py; px = e.clientX; py = e.clientY; moved += Math.abs(dx) + Math.abs(dy);
  root.rotation.y += dx * .01; root.rotation.x = Math.max(-1.5, Math.min(1.5, root.rotation.x + dy * .01));
});
el.addEventListener('pointerup', e => { dragging = false; wrap.style.cursor = 'grab'; if (moved < 5) pick(e); });
el.addEventListener('wheel', e => {
  e.preventDefault();
  camera.position.z = Math.max(3, Math.min(90, camera.position.z * (1 + Math.sign(e.deltaY) * .08)));
}, {passive: false});

const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(), info = document.getElementById('info');
function pick(e) {
  const r = el.getBoundingClientRect();
  mouse.x = ((e.clientX - r.left) / r.width) * 2 - 1; mouse.y = -((e.clientY - r.top) / r.height) * 2 + 1;
  ray.setFromCamera(mouse, camera);
  const hit = ray.intersectObjects(meshes)[0];
  if (hit) {
    const o = hit.object.userData;
    info.innerHTML = '<b>' + esc(o.label || o.id) + '</b><br>' + esc(o.info || 'No description.');
    info.style.display = 'block';
  } else { info.style.display = 'none'; }
}

document.getElementById('bPause').onclick = e => { paused = !paused; e.target.textContent = paused ? '▶ Play' : '⏸ Pause'; };
document.getElementById('bSpin').onclick = () => { auto = auto ? 0 : (S.autorotate || 0.4); };
document.getElementById('bReset').onclick = () => { camera.position.z = S.camera; root.rotation.set(S.tilt, 0, 0); info.style.display = 'none'; };
window.addEventListener('resize', () => { renderer.setSize(W(), H()); camera.aspect = W() / H(); camera.updateProjectionMatrix(); });

const tmp = new THREE.Vector3();
function frame(now) {
  requestAnimationFrame(frame);
  const dt = Math.min((now - last) / 1000, 0.05); last = now;
  const step = paused ? 0 : dt; t += step;
  if (auto && !dragging) root.rotation.y += auto * dt;
  update(t, step);
  scene.updateMatrixWorld(true);
  S.objects.forEach(o => {
    if (!o.lbl) return;
    o.mesh.getWorldPosition(tmp); tmp.project(camera);
    if (tmp.z > 1) { o.lbl.style.display = 'none'; return; }
    o.lbl.style.display = 'block';
    o.lbl.style.left = ((tmp.x + 1) / 2 * W()) + 'px'; o.lbl.style.top = ((1 - tmp.y) / 2 * H()) + 'px';
  });
  renderer.render(scene, camera);
}
requestAnimationFrame(frame);
</script>
"""


def render_3d(scene, height=545):
    payload = json.dumps(scene).replace("</", "<\\/")
    components.html(THREE_HTML.replace("__SCENE__", payload), height=height)
    if scene.get("description"):
        st.caption(f"💡 {scene['description']}")


# ════════════════════════════════════════════════════════════════════
# Auth page
# ════════════════════════════════════════════════════════════════════
def auth_page():
    st.markdown(
        '<div class="hero big"><div class="hero-title">🔬 Science Made Simple</div>'
        '<div class="hero-sub">Explain it • See it in 3D • Quiz yourself — science that finally clicks.</div></div>',
        unsafe_allow_html=True,
    )
    _, mid, _ = st.columns([1, 1.6, 1])
    with mid:
        count = db_exec("SELECT COUNT(*) AS c FROM users", fetch=True)[0]["c"]
        st.progress(min(count / MAX_USERS, 1.0), text=f"👥 {count}/{MAX_USERS} learner seats taken")
        tab_login, tab_reg = st.tabs(["🔑 Log in", "✨ Create account"])

        with tab_login:
            with st.form("login_form"):
                u = st.text_input("Username")
                p = st.text_input("Password", type="password")
                go = st.form_submit_button("Log in")
            if go:
                row = authenticate(u, p)
                if row:
                    start_session(row)
                    st.rerun()
                else:
                    st.error("Wrong username or password.")

        with tab_reg:
            if count >= MAX_USERS:
                st.warning(f"All {MAX_USERS} seats are taken. Ask the admin to free one up.")
            else:
                with st.form("register_form"):
                    u = st.text_input("Choose a username", key="reg_user")
                    p = st.text_input("Choose a password (6+ characters)", type="password", key="reg_pw")
                    avatar = st.selectbox("Pick your avatar", AVATARS)
                    go = st.form_submit_button("Create my account")
                if go:
                    ok, msg = register_user(u, p, avatar)
                    if ok:
                        start_session(authenticate(u, p))
                        st.rerun()
                    else:
                        st.error(msg)


# ════════════════════════════════════════════════════════════════════
# Sidebar
# ════════════════════════════════════════════════════════════════════
def logout():
    for k in ("user", "lesson", "quiz", "custom_scene", "last_tick", "pending_topic"):
        st.session_state.pop(k, None)


def sidebar():
    u = st.session_state.user
    with st.sidebar:
        st.markdown(
            f'<div class="user-pill"><span class="av">{u["avatar"]}</span>'
            f'<div><b>{html.escape(u["username"])}</b><br><small>Science explorer</small></div></div>',
            unsafe_allow_html=True,
        )
        st.selectbox("🎚️ Explain it like I'm…", list(LEVELS), index=1, key="level")
        if not server_key():
            st.text_input("🔑 Groq API key", type="password", key="api_key",
                          help="Free key at console.groq.com/keys (or set GROQ_API_KEY in .env)")
        row = db_exec("SELECT app_seconds FROM users WHERE id=?", (u["id"],), fetch=True)[0]
        st.caption(f"⏱️ Time in app: {fmt_time(row['app_seconds'])}")
        st.button("🚪 Log out", on_click=logout)
        st.caption(f"Model: `{MODEL_NAME}`")


# ════════════════════════════════════════════════════════════════════
# Learn tab
# ════════════════════════════════════════════════════════════════════
def set_pending(topic):
    st.session_state.pending_topic = topic


def generate_lesson(topic, want_diagram, want_3d):
    level = st.session_state.get("level", "Teen (13-16)")
    st.markdown(f"### 🔭 {topic}")
    try:
        gen = llm_text_stream(explain_system(level), f"Explain: {topic}")
        with st.spinner("🧠 Thinking…"):
            first = next(gen, "")
        text = st.write_stream(itertools.chain([first], gen))
    except Exception as e:
        st.error(f"⚠️ {e}")
        return
    lesson = {"topic": topic, "level": level, "explanation": text, "diagram": None, "scene": None}
    if want_diagram:
        with st.spinner("🗺️ Drawing concept map…"):
            try:
                lesson["diagram"] = make_diagram(topic)
            except Exception:
                pass
    if want_3d:
        with st.spinner("🧊 Building 3D model…"):
            try:
                lesson["scene"] = make_scene(topic)
            except Exception:
                pass
    st.session_state.lesson = lesson
    st.rerun()


def render_lesson(lesson):
    st.markdown(f"### 🔭 {lesson['topic']}")
    t1, t2, t3 = st.tabs(["📖 Explanation", "🗺️ Concept map", "🧊 3D model"])
    with t1:
        st.markdown(lesson["explanation"])
        st.success("🧠 Ready to test yourself? Head to the **Quiz** tab — your topic is pre-filled!")
    with t2:
        if lesson["diagram"]:
            st.graphviz_chart(lesson["diagram"])
        else:
            st.info("No concept map yet for this topic.")
            if st.button("🗺️ Generate concept map", key="gen_diagram"):
                with st.spinner("Drawing…"):
                    try:
                        lesson["diagram"] = make_diagram(lesson["topic"])
                    except Exception as e:
                        st.error(f"⚠️ {e}")
                st.rerun()
    with t3:
        if lesson["scene"]:
            render_3d(lesson["scene"])
        else:
            st.info("No 3D model yet for this topic.")
            if st.button("🧊 Generate 3D model", key="gen_scene"):
                with st.spinner("Building…"):
                    try:
                        lesson["scene"] = make_scene(lesson["topic"])
                    except Exception as e:
                        st.error(f"⚠️ {e}")
                st.rerun()


def learn_tab():
    st.subheader("What do you want to understand today?")
    with st.form("learn_form"):
        typed = st.text_input("Topic", placeholder="e.g. Why is the sky blue?", label_visibility="collapsed")
        c1, c2, c3 = st.columns([1, 1, 1])
        want_diagram = c1.toggle("🗺️ Concept map", value=True)
        want_3d = c2.toggle("🧊 3D model", value=True)
        with c3:
            submitted = st.form_submit_button("✨ Explain it!")

    st.caption("…or try one of these:")
    for col, (label, topic) in zip(st.columns(len(CHIPS)), CHIPS):
        col.button(label, key=f"chip_{label}", on_click=set_pending, args=(topic,))

    topic = None
    if st.session_state.get("pending_topic"):
        topic = st.session_state.pop("pending_topic")
    elif submitted and typed.strip():
        topic = typed.strip()

    if topic:
        generate_lesson(topic, want_diagram, want_3d)
    elif st.session_state.get("lesson"):
        render_lesson(st.session_state.lesson)
    else:
        st.info("👆 Type any science topic or tap a chip. You'll get an explanation, a concept map and an interactive 3D model.")


# ════════════════════════════════════════════════════════════════════
# 3D Lab tab
# ════════════════════════════════════════════════════════════════════
def lab_tab():
    st.subheader("🧊 Interactive 3D Lab")
    t_lib, t_ai = st.tabs(["📦 Model library", "✨ Build a model with AI"])
    with t_lib:
        choice = st.selectbox("Pick a model", list(BUILTIN_SCENES))
        render_3d(sanitize_scene(BUILTIN_SCENES[choice]()))
    with t_ai:
        with st.form("scene_form"):
            topic = st.text_input("What should I build?", placeholder="e.g. Layers of the Earth, a plant cell, a magnet's field…")
            go = st.form_submit_button("🛠️ Build 3D model")
        if go and topic.strip():
            with st.spinner("Building your model…"):
                try:
                    scene = make_scene(topic.strip())
                    if scene:
                        st.session_state.custom_scene = scene
                    else:
                        st.error("I couldn't build that one — try rephrasing.")
                except Exception as e:
                    st.error(f"⚠️ {e}")
        if st.session_state.get("custom_scene"):
            render_3d(st.session_state.custom_scene)


# ════════════════════════════════════════════════════════════════════
# Quiz tab (MCQ + flashcards)
# ════════════════════════════════════════════════════════════════════
def quit_quiz():
    st.session_state.quiz = None


def retake_quiz():
    q = st.session_state.quiz
    random.shuffle(q["items"])
    q.update(state="running", started_at=time.time(), nonce=random.randint(0, 10**9),
             idx=0, got=0, missed=[], flipped=False, celebrated=False)


def flip_card():
    st.session_state.quiz["flipped"] = True


def mark_card(got):
    q = st.session_state.quiz
    if got:
        q["got"] += 1
    else:
        q["missed"].append(q["idx"])
    q["idx"] += 1
    q["flipped"] = False
    if q["idx"] >= len(q["items"]):
        duration = time.time() - q["started_at"]
        save_attempt(q["topic"], "Flashcards", q["difficulty"], q["got"], len(q["items"]), duration)
        q.update(state="done", duration=duration, score=q["got"])


def score_card(score, total, duration, q):
    pct = round(100 * score / total)
    msg = ("🏆 Outstanding!" if pct >= 90 else "🌟 Great job!" if pct >= 70
           else "👍 Good effort!" if pct >= 50 else "💪 Keep practising!")
    st.markdown(
        f'<div class="score-card"><div class="big">{score}/{total}</div>'
        f"<div>{pct}% • {msg}</div><div>⏱️ {fmt_time(duration)}</div></div>",
        unsafe_allow_html=True,
    )
    if pct >= 80 and not q.get("celebrated"):
        q["celebrated"] = True
        st.balloons()


def quiz_setup():
    st.subheader("🧠 Test yourself")
    default_topic = (st.session_state.get("lesson") or {}).get("topic", "")
    c1, c2 = st.columns([2, 1])
    topic = c1.text_input("Quiz topic", value=default_topic, placeholder="e.g. Photosynthesis")
    mode = c2.radio("Format", ["MCQ", "Flashcards"], horizontal=True,
                    format_func=lambda m: "📝 MCQ" if m == "MCQ" else "🃏 Flashcards")
    c3, c4 = st.columns(2)
    diff = c3.select_slider("Difficulty", ["Easy", "Medium", "Hard"], value="Medium")
    n = c4.slider("How many?", 3, 10, 5)

    if st.button("🚀 Start quiz"):
        if not topic.strip():
            st.warning("Enter a topic first.")
            return
        with st.spinner("Crafting your questions…"):
            try:
                items = make_quiz(topic.strip(), mode, diff, n)
            except Exception as e:
                st.error(f"⚠️ {e}")
                return
        if not items:
            st.error("I couldn't generate that quiz — please try again.")
            return
        st.session_state.quiz = {
            "topic": topic.strip(), "mode": mode, "difficulty": diff, "items": items,
            "started_at": time.time(), "state": "running", "nonce": random.randint(0, 10**9),
            "idx": 0, "got": 0, "missed": [], "flipped": False, "celebrated": False,
        }
        st.rerun()


def mcq_run(q):
    st.subheader(f"📝 {q['topic']} · {q['difficulty']}")
    st.caption(f"{len(q['items'])} questions • your timer is running ⏱️")
    with st.form(f"mcq_{q['nonce']}"):
        for i, it in enumerate(q["items"]):
            st.markdown(f"**Q{i + 1}. {it['question']}**")
            st.radio("answer", it["options"], index=None, key=f"ans_{q['nonce']}_{i}", label_visibility="collapsed")
        submitted = st.form_submit_button("✅ Submit answers")
    if submitted:
        answers = [st.session_state.get(f"ans_{q['nonce']}_{i}") for i in range(len(q["items"]))]
        score = sum(1 for a, it in zip(answers, q["items"]) if a is not None and a == it["options"][it["answer"]])
        duration = time.time() - q["started_at"]
        save_attempt(q["topic"], "MCQ", q["difficulty"], score, len(q["items"]), duration)
        q.update(state="done", answers=answers, score=score, duration=duration)
        st.rerun()
    st.button("❌ Quit quiz", key="quit_mcq", on_click=quit_quiz)


def mcq_done(q):
    st.subheader(f"📝 Results — {q['topic']}")
    score_card(q["score"], len(q["items"]), q["duration"], q)
    for i, (it, ans) in enumerate(zip(q["items"], q["answers"])):
        correct = it["options"][it["answer"]]
        ok = ans == correct
        with st.expander(f"{'✅' if ok else '❌'} Q{i + 1}. {it['question']}", expanded=not ok):
            st.markdown(f"**Your answer:** {ans if ans else '— not answered —'}")
            if not ok:
                st.markdown(f"**Correct answer:** {correct}")
            if it["explanation"]:
                st.info(it["explanation"])
    c1, c2 = st.columns(2)
    c1.button("🔄 Retake", key="retake_mcq", on_click=retake_quiz)
    c2.button("🆕 New quiz", key="new_mcq", on_click=quit_quiz)


def flash_run(q):
    items, i = q["items"], q["idx"]
    st.subheader(f"🃏 {q['topic']} · {q['difficulty']}")
    st.progress(i / len(items), text=f"Card {i + 1} of {len(items)}  •  ✅ {q['got']} known")
    side = "back" if q["flipped"] else "front"
    st.markdown(
        f'<div class="flashcard {side}"><div class="tag">{"ANSWER" if q["flipped"] else "QUESTION"}</div>'
        f'<div class="txt">{html.escape(items[i][side])}</div></div>',
        unsafe_allow_html=True,
    )
    if not q["flipped"]:
        st.button("🔄 Flip card", key="flip", on_click=flip_card)
    else:
        c1, c2 = st.columns(2)
        c1.button("✅ Got it", key="got_it", on_click=mark_card, args=(True,))
        c2.button("🔁 Review again", key="review", on_click=mark_card, args=(False,))
    st.button("❌ Quit", key="quit_flash", on_click=quit_quiz)


def flash_done(q):
    st.subheader(f"🃏 Results — {q['topic']}")
    score_card(q["score"], len(q["items"]), q["duration"], q)
    if q["missed"]:
        st.markdown("#### 🔁 Cards to review")
        for idx in q["missed"]:
            with st.expander(q["items"][idx]["front"]):
                st.markdown(q["items"][idx]["back"])
    else:
        st.success("You knew every card! 🎉")
    c1, c2 = st.columns(2)
    c1.button("🔄 Study again", key="retake_flash", on_click=retake_quiz)
    c2.button("🆕 New quiz", key="new_flash", on_click=quit_quiz)


def quiz_tab():
    q = st.session_state.get("quiz")
    if not q:
        quiz_setup()
    elif q["state"] == "running":
        (mcq_run if q["mode"] == "MCQ" else flash_run)(q)
    else:
        (mcq_done if q["mode"] == "MCQ" else flash_done)(q)


# ════════════════════════════════════════════════════════════════════
# Profile tab
# ════════════════════════════════════════════════════════════════════
def profile_tab():
    u = st.session_state.user
    row = db_exec("SELECT * FROM users WHERE id=?", (u["id"],), fetch=True)[0]
    with closing(db()) as conn:
        df = pd.read_sql_query(
            "SELECT topic, mode, difficulty, score, total, duration_sec, taken_at "
            "FROM quiz_attempts WHERE user_id=? ORDER BY id",
            conn, params=(u["id"],),
        )
    st.markdown(f"### {u['avatar']} {u['username']}'s profile")
    st.caption(f"Member since {row['created_at'][:10]} • {row['login_count']} logins")

    cols = st.columns(5)
    cols[4].metric("⏱️ Time in app", fmt_time(row["app_seconds"]))
    if df.empty:
        cols[0].metric("📝 Quizzes taken", 0)
        cols[1].metric("🎯 Average score", "–")
        cols[2].metric("🏅 Best score", "–")
        cols[3].metric("🧠 Quiz time", "0s")
        st.info("No quizzes yet — take one in the **Quiz** tab and your results will show up here!")
    else:
        df["pct"] = (100 * df["score"] / df["total"]).round(0)
        cols[0].metric("📝 Quizzes taken", len(df))
        cols[1].metric("🎯 Average score", f"{df['pct'].mean():.0f}%")
        cols[2].metric("🏅 Best score", f"{df['pct'].max():.0f}%")
        cols[3].metric("🧠 Quiz time", fmt_time(df["duration_sec"].sum()))

        st.markdown("#### 📈 Score trend")
        trend = df[["pct"]].rename(columns={"pct": "Score %"})
        trend.index = range(1, len(trend) + 1)
        st.line_chart(trend)

        st.markdown("#### 🗂️ Quiz history")
        hist = df.iloc[::-1].copy()
        hist["Marks"] = hist["score"].astype(str) + "/" + hist["total"].astype(str)
        hist["Time spent"] = hist["duration_sec"].apply(fmt_time)
        hist = hist.rename(columns={"taken_at": "When", "topic": "Topic", "mode": "Format",
                                    "difficulty": "Level", "pct": "Score %"})
        st.dataframe(hist[["When", "Topic", "Format", "Level", "Marks", "Score %", "Time spent"]], hide_index=True)

    with st.expander("🏆 Learner leaderboard"):
        lb = db_exec(
            "SELECT u.username, u.avatar, COUNT(q.id) AS quizzes, "
            "ROUND(AVG(100.0 * q.score / q.total), 1) AS avg_score "
            "FROM users u LEFT JOIN quiz_attempts q ON q.user_id = u.id "
            "GROUP BY u.id ORDER BY avg_score DESC, quizzes DESC",
            fetch=True,
        )
        st.dataframe(
            pd.DataFrame([{"Learner": f"{r['avatar']} {r['username']}", "Quizzes": r["quizzes"],
                           "Avg score %": r["avg_score"]} for r in lb]),
            hide_index=True,
        )


# ════════════════════════════════════════════════════════════════════
# Main
# ════════════════════════════════════════════════════════════════════
def main():
    init_db()
    st.markdown(CSS, unsafe_allow_html=True)
    if not st.session_state.get("user"):
        auth_page()
        return

    tick()
    sidebar()
    u = st.session_state.user
    st.markdown(
        f'<div class="hero"><div class="hero-title">🔬 Science Made Simple</div>'
        f'<div class="hero-sub">Welcome back, {html.escape(u["username"])} {u["avatar"]} — '
        f"what shall we explore today?</div></div>",
        unsafe_allow_html=True,
    )
    t_learn, t_quiz, t_lab, t_profile = st.tabs(["📚 Learn", "🧠 Quiz", "🧊 3D Lab", "👤 My Profile"])
    with t_learn:
        learn_tab()
    with t_quiz:
        quiz_tab()
    with t_lab:
        lab_tab()
    with t_profile:
        profile_tab()


main()
