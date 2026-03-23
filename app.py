import requests
import json
import os
import time
import random
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_from_directory
import sys
sys.path.insert(0, os.path.dirname(__file__))
from natal_calculator import calculate_natal_type_from_dob

app = Flask(__name__, static_folder='static', static_url_path='/static')

# ─── API Configuration ─────────────────────────────────────────────────────────
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

# Multi-model fallback list — tries best model first, falls back gracefully
GEMINI_MODELS = [
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-1.5-flash",
    "gemini-1.5-flash-8b",
    "gemini-1.5-pro",
]

# Vertex AI config (optional — set these env vars to use Vertex instead of AI Studio)
VERTEX_PROJECT   = os.environ.get('VERTEX_PROJECT')
VERTEX_LOCATION  = os.environ.get('VERTEX_LOCATION', 'us-central1')
USE_VERTEX       = bool(VERTEX_PROJECT)

# ─── Load Data ─────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(__file__)

with open(os.path.join(BASE_DIR, 'kajole_rag.json'), 'r') as f:
    KAJOLE_RAG = json.load(f)

with open(os.path.join(BASE_DIR, 'kajole_system_prompt.txt'), 'r') as f:
    SYSTEM_PROMPT_TEMPLATE = f.read()

# Load legacy RAG files if present (for Gravitor Code depth)
try:
    with open(os.path.join(BASE_DIR, 'deepsyke_core_rag.json'), 'r') as f:
        DEEPSYKE_CORE = json.load(f)
except FileNotFoundError:
    DEEPSYKE_CORE = {}

try:
    with open(os.path.join(BASE_DIR, 'gravitor_code_rag.json'), 'r') as f:
        GRAVITOR_CODE = json.load(f)
except FileNotFoundError:
    GRAVITOR_CODE = {}

# ─── In-memory session store ────────────────────────────────────────────────────
conversations = {}

# ─── Cultural Avatars ──────────────────────────────────────────────────────────
KAJOLE_CAS = KAJOLE_RAG.get('cultural_avatar_guidelines', {}).get('kajole_avatars', {
    'female': ['Dua Lipa', 'Rihanna', 'Zendaya', 'Bella Hadid', 'Emily Ratajkowski',
               'Sydney Sweeney', 'Ana de Armas', 'Margot Robbie', 'Florence Pugh', 'Lizzo'],
    'male':   ['Harry Styles', 'Bad Bunny', 'Timothée Chalamet', 'Idris Elba',
               'Michael B. Jordan', 'Jacob Elordi', 'Glen Powell', 'Pedro Pascal',
               'Paul Mescal', 'Austin Butler']
})

ca_rotation_tracker = {}

# ─── Helpers ───────────────────────────────────────────────────────────────────

def get_archetype(natal_type: str, gender: str):
    """Map natal type + gender → archetype, description, nicknames."""
    try:
        mapping     = KAJOLE_RAG['archetype_mappings'][natal_type][gender]
        archetype   = mapping['primary']
        description = mapping['description']
        nicknames   = KAJOLE_RAG['archetype_nicknames'].get(archetype, [archetype])
        return archetype, description, nicknames
    except KeyError:
        return 'Mystic', 'Intensely magnetic and deeply sensual.', ['the Electric One']


def create_contextual_greeting(profile: dict) -> str:
    """Create an archetype-aware opening message that sets the Kajole tone."""
    name       = profile['name']
    gender     = profile['gender']
    archetype, description, nicknames = get_archetype(profile['natal_type'], gender)
    nickname   = nicknames[0] if nicknames else name

    greetings = {
        'Mystic': [
            f"Hey {name}! Okay so based on your profile you're giving serious Mystic energy — and honestly? That tracks. "
            f"You have this rare combination of intense presence and deep sensuality that makes you genuinely unforgettable in the dating world. "
            f"Like, people don't just want you — they think about you for months after. "
            f"That's a power most people don't know how to use, but we're about to change that. What's going on in your dating life right now?",

            f"Welcome to Kajole, {name}! So I've looked at your profile and you're a Mystic — which means your natural chemistry is the kind that hits people like a freight train they didn't see coming. "
            f"Deep, magnetic, completely present in a way that makes whoever you're with feel like the only person alive. "
            f"Let's talk about how to channel that energy into the connections you actually want. What are you navigating right now?"
        ],
        'Maiden': [
            f"Hey {name}! Love that you're here. Your profile is giving Maiden energy — which means you're authentically warm, genuinely playful, and way more sexually confident than most people expect. "
            f"Your realness is literally your superpower in dating. People feel completely themselves around you AND completely attracted to you at the same time. "
            f"That's not common. Let's make sure you're using it. What's happening in your dating life?",

            f"Welcome, {name}! Okay so you're a Maiden — and I mean that in the best possible way. "
            f"You bring this genuine heat that most people only perform. When you're into someone, they FEEL it and it's magnetic. "
            f"Kajole is all about empowered connections, and you're already wired for exactly that. Tell me what you're working with right now."
        ],
        'Queen': [
            f"Hey {name}. Based on your profile you're a Queen — and honestly the energy checks out. "
            f"You know what you want, you have standards that aren't up for debate, and you move through the dating world with a confidence that's genuinely rare. "
            f"On Kajole, that's not just an asset — it's the whole vibe. Your selectivity IS your seduction. "
            f"Let's talk about how to use it. What are you looking to navigate?",

            f"Welcome to Kajole, {name}! You're giving Queen archetype all day — discerning, confident, unapologetically yourself. "
            f"You're not here for just anyone, which means when you DO choose someone, it means something. "
            f"That's a powerful position to date from. What's on your mind right now?"
        ],
        'Huntress': [
            f"Hey {name}! You're a Huntress — and honestly, Kajole was basically built for you. "
            f"Bold, free, sexually liberated, completely self-possessed. You go after what you want and you don't apologize for it. "
            f"Your energy in the dating world is genuinely rare and magnetic as hell. "
            f"Let's make sure you're hunting smart AND having the best time possible. What's going on?",

            f"Welcome, {name}! Huntress energy — I see it, I love it. You're the kind of person who sees something they want and moves on it without overthinking. "
            f"That boldness is so attractive it's almost unfair. On Kajole, that energy is celebrated. Let's talk about what you're after right now."
        ],
        'Magician': [
            f"Hey {name}! Your profile is giving Magician — and that's a rare energy. "
            f"You read people and rooms on a frequency most people don't even have access to. You create encounters that feel tailored, mysterious, unforgettable. "
            f"Your challenge isn't the reading — it's the executing. We're about to work on that. What's happening in your dating world?",

            f"Welcome to Kajole, {name}! You're a Magician — which means you're the guy who leaves people thinking 'what just happened to me?' in the best way. "
            f"That perceptiveness, that depth, that ability to give someone exactly what they didn't know they needed? "
            f"Devastating combination when deployed correctly. Tell me what you're working with."
        ],
        'Knight': [
            f"Hey {name}! You're a Knight — passionate, present, the kind of person who makes whoever they're with feel genuinely desired. "
            f"And here's the thing most people don't know about Knights: you're a lot more intense than you let on, and when that heat comes out? Unforgettable. "
            f"Let's help you own that energy. What's going on in your dating life right now?",

            f"Welcome to Kajole, {name}! Knight energy is something special — you pursue with warmth and romantic intention, and then you deliver heat when the moment is right. "
            f"You worship your partners and they feel every bit of it. The goal is getting comfortable letting that side out sooner. "
            f"What are you navigating right now?"
        ],
        'Warrior': [
            f"Hey {name}! Your profile is giving Warrior — confident, driven, you approach dating the way you approach everything: to win. "
            f"Your directness and energy are honestly electric to be around. "
            f"Kajole is the perfect place for that energy because here, pursuing what you want is the whole point. "
            f"Tell me what you're going after right now.",

            f"Welcome to Kajole, {name}! You're a Warrior — and that decisiveness and confidence? "
            f"Incredibly attractive, no cap. People are drawn to someone who knows what they want and moves toward it. "
            f"Let's make sure you're channeling that right. What's happening in your world?"
        ],
        'King': [
            f"Hey {name}. You're a King — natural authority, decisive, the kind of presence that creates gravitational pull without effort. "
            f"People feel your intention before you say a word. That's genuinely rare. "
            f"Kajole is about empowered connections and you're already coming in with exactly the right energy. "
            f"What are you working on right now?",

            f"Welcome to Kajole, {name}! King archetype — and I can already tell you don't chase, you attract. "
            f"Your command and confidence create a pull that most people spend years trying to manufacture. "
            f"The work for you is combining that authority with genuine presence, which we can absolutely get into. "
            f"What's on your mind?"
        ]
    }

    lines = greetings.get(archetype, greetings['Mystic'])
    greeting = random.choice(lines)

    goals = profile.get('goals', '').strip()
    if goals:
        greeting += f"\n\nYou mentioned you're looking for {goals} — perfect, let's make that happen."

    return greeting


def build_system_prompt(profile: dict, conversation_history: list) -> str:
    """Assemble the full prompt with rotated RAG content to prevent repetition."""
    natal_type = profile['natal_type']
    gender     = profile['gender']
    archetype, description, nicknames = get_archetype(natal_type, gender)

    msg_count = len(conversation_history)

    user_info  = f"\n# USER PROFILE\n"
    user_info += f"Name: {profile['name']}\n"
    user_info += f"Archetype: {archetype}\n"
    user_info += f"Archetype Description: {description}\n"
    user_info += f"Nickname Options: {', '.join(nicknames[:3])}\n"
    user_info += f"Gender: {gender}\n"

    if profile.get('goals'):
        user_info += f"\nWhat they're looking for: {profile['goals']}\n"
    if profile.get('challenges'):
        user_info += f"Their challenges: {profile['challenges']}\n"
    if profile.get('improvements'):
        user_info += f"What they want to improve: {profile['improvements']}\n"

    # Relationship context
    relationships = profile.get('relationships', [])
    if relationships:
        user_info += "\n# PEOPLE IN THEIR LIFE\n"
        for rel in relationships:
            rel_type = rel.get('natal_type', 'Unknown')
            rel_arch, _, _ = get_archetype(rel_type, rel.get('gender', 'male'))
            user_info += f"- {rel['name']} ({rel.get('gender', '')}): {rel.get('type', 'unknown')} — {rel_arch} archetype\n"

    # Archetype deep dive
    arch_comm = KAJOLE_RAG.get('archetype_communication_styles', {}).get(archetype, {})
    user_info += f"\n# ARCHETYPE: {archetype.upper()}\n"
    user_info += f"{description}\n"

    # ── Rotate content sections based on conversation depth ──────────────────
    if msg_count <= 3:
        # Early: communication style and chemistry
        if arch_comm:
            user_info += "\n# HOW THEY NATURALLY CONNECT\n"
            user_info += f"Approach: {arch_comm.get('approach', '')}\n"
            user_info += f"Language style: {arch_comm.get('language', '')}\n"
            user_info += f"Dating advice focus: {arch_comm.get('dating_advice_focus', '')}\n"
            user_info += f"Their hookup energy: {arch_comm.get('hookup_specific', '')}\n"

        chem = KAJOLE_RAG.get('chemistry_building', {})
        if chem:
            user_info += "\n# CHEMISTRY PRINCIPLES\n"
            for p in chem.get('principles', [])[:4]:
                user_info += f"- {p}\n"

    elif msg_count <= 6:
        # Mid: texting + attraction science
        texting = KAJOLE_RAG.get('texting_strategies', {})
        if texting:
            user_info += "\n# TEXTING STRATEGY\n"
            for p in texting.get('general_principles', [])[:3]:
                user_info += f"- {p}\n"
            arch_text = texting.get('archetype_specific', {}).get(archetype, '')
            if arch_text:
                user_info += f"\nFor their archetype: {arch_text}\n"

        attr = KAJOLE_RAG.get('attraction_principles', {})
        if attr:
            user_info += "\n# ATTRACTION PRINCIPLES\n"
            for k, v in list(attr.items())[:4]:
                user_info += f"- {v}\n"

    elif msg_count <= 9:
        # Later: advanced techniques + Kajole hookup guide
        adv = KAJOLE_RAG.get('advanced_seduction_techniques', {})
        if adv:
            user_info += "\n# ADVANCED CHEMISTRY MOVES\n"
            for t in adv.get('techniques', [])[:3]:
                user_info += f"- {t.get('name', '')}: {t.get('description', '')} — {t.get('why_it_works', '')}\n"

        hookup = KAJOLE_RAG.get('kajole_hookup_guide', {})
        if hookup:
            user_info += "\n# KAJOLE HOOKUP GUIDE\n"
            before = hookup.get('before', {})
            user_info += f"Before: {before.get('mindset', '')} {before.get('communication', '')}\n"
            during = hookup.get('during', {})
            user_info += f"During: {during.get('presence', '')} {during.get('communication', '')}\n"

    else:
        # Deep: rotate through Gravitor, NLP, gender advice, chemistry science
        rotation = msg_count % 5

        if rotation == 0 and GRAVITOR_CODE.get('gravitor_types'):
            grav_map = {'Mystic': 'SS', 'Magician': 'SS', 'Maiden': 'SD', 'Knight': 'SD',
                        'Queen': 'DS', 'Warrior': 'DS', 'Huntress': 'DD', 'King': 'DD'}
            gkey = grav_map.get(archetype)
            gtype = GRAVITOR_CODE['gravitor_types'].get(gkey, {}) if gkey else {}
            if gtype:
                user_info += "\n# DEEP CHEMISTRY INSIGHTS\n"
                user_info += f"Core energy: {gtype.get('name', '')}\n"
                user_info += f"Profile: {gtype.get('neurochemical_profile', '')}\n"
                themes = gtype.get('gravitor_themes', [])
                if themes:
                    user_info += "\nThemes to weave in:\n"
                    for t in themes[:4]:
                        user_info += f"- {t}\n"

        elif rotation == 1:
            nlp = KAJOLE_RAG.get('nlp_techniques', {})
            if nlp:
                user_info += "\n# LANGUAGE TECHNIQUES\n"
                for t in nlp.get('techniques', [])[:3]:
                    user_info += f"- {t}\n"
            patterns = KAJOLE_RAG.get('seductive_language_patterns', {})
            arch_patterns = patterns.get('archetype_specific', {}).get(archetype, [])
            if arch_patterns:
                user_info += "\n# POWER LINES FOR THEIR ARCHETYPE\n"
                for p in arch_patterns[:2]:
                    user_info += f"- {p}\n"

        elif rotation == 2:
            gender_advice = KAJOLE_RAG.get('dating_advice_by_gender', {})
            advice_list = gender_advice.get(gender, [])
            if advice_list:
                user_info += f"\n# KAJOLE ADVICE FOR {gender.upper()}S\n"
                for a in advice_list[:4]:
                    user_info += f"- {a}\n"

        elif rotation == 3:
            neuro = KAJOLE_RAG.get('neurochemistry_and_attraction', {})
            if neuro:
                user_info += "\n# CHEMISTRY SCIENCE\n"
                for chem_name, chem_data in list(neuro.items())[:3]:
                    if isinstance(chem_data, dict):
                        user_info += f"{chem_name.title()}: {chem_data.get('in_dating', '')}\n"

        else:
            # Chemistry move + conversation starters
            if arch_comm.get('chemistry_move'):
                user_info += f"\n# SIGNATURE CHEMISTRY MOVE FOR THIS ARCHETYPE\n"
                user_info += f"{arch_comm['chemistry_move']}\n"
            starters = KAJOLE_RAG.get('conversation_starters', {})
            arch_starters = starters.get('archetype_specific', {}).get(archetype, [])
            if arch_starters:
                user_info += "\n# CONVERSATION STARTERS THAT WORK FOR THEM\n"
                for s in arch_starters[:3]:
                    user_info += f"- {s}\n"

    # Philosophy reminder
    kajole_phil = KAJOLE_RAG.get('kajole_philosophy', {})
    user_info += f"\n# KAJOLE PHILOSOPHY (Always in your DNA)\n"
    user_info += f"{kajole_phil.get('core_belief', '')}\n"
    user_info += f"{kajole_phil.get('anti_shame', '')}\n"

    # Conversation history
    history_text = "\n# CONVERSATION SO FAR\n"
    for msg in conversation_history[-12:]:
        role = "THEM" if msg['role'] == 'user' else "KAJ"
        history_text += f"{role}: {msg['content']}\n\n"

    # Assemble
    system_prompt = SYSTEM_PROMPT_TEMPLATE
    system_prompt = system_prompt.replace('{user_name}', profile['name'])
    system_prompt = system_prompt.replace('{archetype}', archetype)
    system_prompt = system_prompt.replace('{nickname}', nicknames[0] if nicknames else profile['name'])

    full_prompt  = system_prompt + "\n\n" + user_info + "\n\n" + history_text
    full_prompt += "\n\n# THEIR MESSAGE:\n{user_message}"
    full_prompt += f"\n\n# KEEP IT FRESH (message #{msg_count})\n"
    full_prompt += "Do NOT repeat archetype/birth date info you've already shared. "
    full_prompt += "Bring a fresh angle — new insight, new tool, new energy. "
    full_prompt += "Keep it real, keep it Kajole, keep it moving forward."

    return full_prompt


def call_ai_api(system_prompt: str, user_message: str, max_retries: int = 2) -> str:
    """
    Call Gemini API with automatic model fallback.
    Tries GEMINI_MODELS in order until one succeeds.
    Supports both AI Studio (API key) and Vertex AI.
    """
    if not GEMINI_API_KEY and not USE_VERTEX:
        return ("Looks like the API key isn't configured yet — drop a GEMINI_API_KEY "
                "environment variable and we'll be good to go!")

    full_prompt = system_prompt.replace('{user_message}', user_message)

    # Truncate if too long
    if len(full_prompt) > 120_000:
        parts       = full_prompt.split('\n\n')
        full_prompt = '\n\n'.join(parts[-25:])

    payload = {
        "contents": [{"parts": [{"text": full_prompt}]}],
        "generationConfig": {
            "temperature": 0.75,
            "maxOutputTokens": 1200,
            "topP": 0.95,
        }
    }

    for model in GEMINI_MODELS:
        for attempt in range(max_retries + 1):
            try:
                if USE_VERTEX:
                    # Vertex AI endpoint
                    from google.auth import default
                    from google.auth.transport.requests import Request as GRequest
                    creds, _ = default()
                    creds.refresh(GRequest())
                    url     = (f"https://{VERTEX_LOCATION}-aiplatform.googleapis.com/v1/"
                               f"projects/{VERTEX_PROJECT}/locations/{VERTEX_LOCATION}/"
                               f"publishers/google/models/{model}:generateContent")
                    headers = {
                        "Authorization": f"Bearer {creds.token}",
                        "Content-Type": "application/json"
                    }
                    resp = requests.post(url, headers=headers, json=payload, timeout=45)
                else:
                    # AI Studio endpoint
                    url  = (f"https://generativelanguage.googleapis.com/v1beta/models/"
                            f"{model}:generateContent?key={GEMINI_API_KEY}")
                    resp = requests.post(url, json=payload, timeout=45)

                if resp.status_code == 200:
                    data = resp.json()
                    candidates = data.get('candidates', [])
                    if candidates:
                        return candidates[0]['content']['parts'][0]['text']

                # 429 = quota exceeded → try next model immediately
                if resp.status_code == 429:
                    print(f"Quota exceeded on {model}, trying next model...")
                    break

                # 5xx errors → retry same model
                if resp.status_code >= 500 and attempt < max_retries:
                    print(f"Server error {resp.status_code} on {model}, retrying ({attempt+1})...")
                    time.sleep(1.5 ** attempt)
                    continue

                print(f"Model {model} returned {resp.status_code}")
                break  # Try next model

            except requests.exceptions.Timeout:
                if attempt < max_retries:
                    print(f"Timeout on {model} attempt {attempt+1}, retrying...")
                    time.sleep(2)
                else:
                    print(f"Timeout on {model} after all retries, trying next model...")
                    break

            except Exception as e:
                print(f"Error calling {model}: {e}")
                if attempt < max_retries:
                    time.sleep(1)
                else:
                    break

    return ("I'm having a quick technical moment — your message is totally safe, just hit send again and I'll be right back with you. 🔥")


def load_cultural_avatars(gender: str, session_id: str = None):
    """Rotating celebrity reference list for this session."""
    try:
        all_names = KAJOLE_CAS.get(gender, KAJOLE_CAS.get('female', []))
        if not all_names:
            return "", []

        if gender not in ca_rotation_tracker:
            ca_rotation_tracker[gender] = 0

        recently_used = []
        if session_id and session_id in conversations:
            recently_used = conversations[session_id].get('last_cas_mentioned', [])

        rotation_pos  = ca_rotation_tracker[gender]
        selected      = []
        want          = random.randint(2, 3)

        for i in range(len(all_names)):
            pos = (rotation_pos + i) % len(all_names)
            ca  = all_names[pos]
            if ca in recently_used:
                continue
            selected.append(ca)
            if len(selected) >= want:
                ca_rotation_tracker[gender] = (pos + 1) % len(all_names)
                break

        if selected:
            ca_text  = "\n# CULTURAL REFERENCES FOR THIS SESSION\n"
            ca_text += f"Selected: {', '.join(selected)}\n"
            ca_text += "Drop these when they genuinely illustrate a point. Keep it current and relevant.\n"
            return ca_text, selected

        return "", []
    except Exception as e:
        print(f"CA load error: {e}")
        return "", []


# ─── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/static/<path:filename>')
def serve_static(filename):
    return send_from_directory('static', filename)

@app.route('/api/health')
def health():
    return jsonify({'status': 'healthy', 'service': 'Kajole Dating Coach', 'models': GEMINI_MODELS})

@app.route('/api/initialize', methods=['POST'])
def initialize():
    """Start a new coaching session."""
    try:
        data          = request.get_json()
        session_id    = data.get('session_id', 'default')
        name          = data.get('name', '').strip()
        dob           = data.get('dob', '')
        gender        = data.get('gender', '')
        goals         = data.get('goals', '')
        challenges    = data.get('challenges', '')
        improvements  = data.get('improvements', '')
        relationships = data.get('relationships', [])

        # Minimal required fields
        if not name or not dob or not gender:
            return jsonify({'success': False, 'error': 'Name, date of birth, and gender are required.'}), 400

        natal_type = calculate_natal_type_from_dob(dob, gender)

        profile = {
            'name':         name,
            'dob':          dob,
            'gender':       gender,
            'natal_type':   natal_type,
            'goals':        goals,
            'challenges':   challenges,
            'improvements': improvements,
            'relationships': []
        }

        for rel in relationships:
            if rel.get('dob') and rel.get('gender'):
                try:
                    rel_natal = calculate_natal_type_from_dob(rel['dob'], rel['gender'])
                    profile['relationships'].append({
                        'name':       rel.get('name', ''),
                        'dob':        rel.get('dob', ''),
                        'gender':     rel.get('gender', ''),
                        'type':       rel.get('type', ''),
                        'natal_type': rel_natal
                    })
                except Exception:
                    pass

        archetype, _, nicknames = get_archetype(natal_type, gender)
        greeting                = create_contextual_greeting(profile)

        conversations[session_id] = {
            'profile':            profile,
            'history':            [{'role': 'assistant', 'content': greeting}],
            'last_cas_mentioned': [],
            'message_count':      0,
        }

        return jsonify({'success': True, 'message': greeting, 'archetype': archetype})

    except Exception as e:
        import traceback; traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/chat', methods=['POST'])
def chat():
    """Handle ongoing conversation."""
    try:
        data       = request.get_json()
        session_id = data.get('session_id', 'default')
        user_msg   = data.get('message', '').strip()

        if not user_msg:
            return jsonify({'success': False, 'error': 'Empty message'}), 400

        if session_id not in conversations:
            return jsonify({
                'success':      False,
                'error':        'Session not found',
                'user_friendly': "Our session got disconnected — let's start fresh!"
            }), 400

        session = conversations[session_id]
        profile = session['profile']

        session['message_count'] = session.get('message_count', 0) + 1
        session['history'].append({'role': 'user', 'content': user_msg})

        system_prompt = build_system_prompt(profile, session['history'])
        response      = call_ai_api(system_prompt, user_msg)

        session['history'].append({'role': 'assistant', 'content': response})

        # Keep history lean (greeting + last 14 messages)
        if len(session['history']) > 15:
            session['history'] = [session['history'][0]] + session['history'][-14:]

        return jsonify({'success': True, 'message': response})

    except Exception as e:
        import traceback; traceback.print_exc()
        return jsonify({
            'success':      False,
            'error':        str(e),
            'user_friendly': "Quick glitch on my end — our conversation is saved, just try again!"
        }), 500


@app.route('/api/models', methods=['GET'])
def list_models():
    """Return the model priority list (useful for debugging)."""
    return jsonify({'models': GEMINI_MODELS, 'vertex_enabled': USE_VERTEX})


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 9025))
    print(f"🔥 Starting Kajole Dating Coach on port {port}")
    print(f"   Models: {', '.join(GEMINI_MODELS)}")
    print(f"   Vertex: {'enabled' if USE_VERTEX else 'disabled (using AI Studio)'}")
    try:
        app.run(host='0.0.0.0', port=port, debug=False)
    except OSError:
        for alt_port in [9026, 9027, 9028]:
            try:
                print(f"   Retrying on port {alt_port}...")
                app.run(host='0.0.0.0', port=alt_port, debug=False)
                break
            except OSError:
                continue