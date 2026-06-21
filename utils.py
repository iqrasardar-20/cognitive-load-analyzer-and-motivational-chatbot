import google.generativeai as genai
from dotenv import load_dotenv
import os
import speech_recognition as sr
import pyttsx3
import time
import random
import threading
import re

load_dotenv()

# ==================== API KEY ====================
GEMINI_API_KEY = "AIzaSyCUA7_HrVtNn6mMaCChLUIyD8l_StzLuu0"

# ==================== REQUEST COUNTER ====================
request_count = 0
MAX_REQUESTS = 18
model = None

print("=" * 50)
print("🔑 Initializing Gemini API...")

try:
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel('gemini-2.5-flash-lite')
    test_response = model.generate_content("Say OK")
    print("✅ Gemini API configured successfully!")
    print("🎯 Chatbot supports INTERRUPT - can stop speaking mid-sentence!")
except Exception as e:
    model = None
    print(f"⚠️ API failed: {e}")

print("=" * 50)

# ==================== GLOBAL SPEECH ENGINE ====================
_speech_engine = None
_speech_lock = threading.Lock()


def get_speech_engine():
    """Get or create speech engine"""
    global _speech_engine
    with _speech_lock:
        if _speech_engine is None:
            _speech_engine = pyttsx3.init()
            _speech_engine.setProperty('rate', 150)
            _speech_engine.setProperty('volume', 0.9)
        return _speech_engine


def stop_speaking():
    """Stop any ongoing speech immediately"""
    global _speech_engine
    with _speech_lock:
        if _speech_engine is not None:
            try:
                _speech_engine.stop()
                print("🔇 Speech stopped - user interrupted")
            except:
                pass


# ==================== CLEAN TEXT FUNCTION ====================
def clean_text_for_speech(text):
    """Remove symbols, emojis, and formatting characters for clean speech"""
    if not text:
        return ""

    text = re.sub(r'[*#_`~>|]', '', text)
    text = re.sub(r'\[.*?\]', '', text)
    text = re.sub(r'\(.*?\)', '', text)

    emoji_pattern = re.compile("["
                               u"\U0001F600-\U0001F64F"
                               u"\U0001F300-\U0001F5FF"
                               u"\U0001F680-\U0001F6FF"
                               u"\U0001F1E0-\U0001F1FF"
                               u"\U00002702-\U000027B0"
                               u"\U000024C2-\U0001F251"
                               "]+", flags=re.UNICODE)
    text = emoji_pattern.sub(r'', text)
    text = re.sub(r'\d+\.\s*', '', text)
    text = ' '.join(text.split())
    return text.strip()


# ==================== TEXT TO SPEECH (INTERRUPTIBLE) ====================
def text_to_speech(text):
    """Convert text to voice - CAN BE INTERRUPTED by new message"""
    # Pehle jo bol raha hai use stop karo
    stop_speaking()

    clean_text = clean_text_for_speech(text)
    if not clean_text or len(clean_text) < 2:
        print("🔇 No clean text to speak")
        return

    print(f"🔊 Speaking: {clean_text[:100]}...")

    def _speak():
        try:
            engine = get_speech_engine()
            engine.say(clean_text)
            engine.runAndWait()
        except Exception as e:
            print(f"TTS Error: {e}")

    threading.Thread(target=_speak, daemon=True).start()


# ==================== SPEECH TO TEXT ====================
def speech_to_text():
    """Convert voice to text"""
    try:
        recognizer = sr.Recognizer()
        with sr.Microphone() as source:
            print("🎤 Listening...")
            recognizer.adjust_for_ambient_noise(source, duration=0.5)
            audio = recognizer.listen(source, timeout=5, phrase_time_limit=5)
            text = recognizer.recognize_google(audio)
            print(f"✅ Recognized: {text}")
            return text
    except:
        return "No speech detected"


# ==================== AI RESPONSE ====================
def get_ai_response(message):
    global request_count, model

    # Jab user naya message bheje, pehle jo bol raha hai usko stop karo
    stop_speaking()

    if model is None:
        response = get_fallback_response(message)
        text_to_speech(response)
        return response

    try:
        prompt = f"""You are a helpful study assistant.
IMPORTANT RULE: Reply in the SAME LANGUAGE as the user's message.
If user writes in Urdu, reply in Urdu.
If user writes in English, reply in English.
Keep responses friendly, encouraging, and concise (max 2-3 sentences).

User: {message}
Assistant:"""

        response = model.generate_content(prompt)
        response_text = response.text
        text_to_speech(response_text)
        request_count += 1
        remaining = MAX_REQUESTS - request_count
        print(f"📊 {remaining} requests remaining")
        return response_text
    except Exception as e:
        response_text = get_fallback_response(message)
        text_to_speech(response_text)
        return response_text


# ==================== FALLBACK RESPONSES ====================
def get_fallback_response(message):
    msg = message.lower()

    # Detect language
    urdu_indicators = ['kia', 'kya', 'kaise', 'kyun', 'mujhe', 'tum', 'ap', 'hai', 'hain', 'mera', 'tera', 'kr', 'raha',
                       'rahi']
    is_urdu = any(word in msg for word in urdu_indicators)

    if is_urdu:
        if 'sleepy' in msg or 'tired' in msg or 'neend' in msg:
            return "Mujhe samajh aa raha hai aap neend mehsoos kar rahe hain. Thoda araam kar lo. 15 minute ki power nap lo."
        elif 'motivate' in msg or 'demotivated' in msg:
            return "Yeh bilkul normal hai. Sirf 5 minute start karo. Chhoti chhoti steps se bari kamyabi milti hai. Tum kar sakte ho."
        elif 'sad' in msg or 'udaas' in msg:
            return "Main samajh sakta hoon tum udaas ho. Gehri sans lo. Main tumhare saath hoon."
        else:
            return "Main aapki parhai mein madad karne ke liye hoon. Mujhe batao - motivation chahiye ya study tips?"
    else:
        if 'sleepy' in msg or 'tired' in msg:
            return "Take a 15 minute power nap. It will refresh your brain."
        elif 'motivate' in msg or 'demotivated' in msg:
            return "Start with just 5 minutes. Small steps build momentum. You've got this."
        elif 'sad' in msg or 'upset' in msg:
            return "Take a deep breath. You're stronger than you think. I'm here for you."
        else:
            return "I'm here to help you study. Ask me for motivation or study tips."


# ==================== COGNITIVE LOAD CALCULATION ====================
def calculate_cognitive_load(mental_effort, frustration, performance):
    effort_score = mental_effort / 10
    frustration_score = frustration / 10
    performance_score = performance / 100

    cognitive_load = (effort_score * 0.4 + frustration_score * 0.3) * (1 + (1 - performance_score) * 0.3)
    cognitive_load = min(max(cognitive_load * 100, 0), 100)

    return round(cognitive_load, 2)


# ==================== GET REMAINING REQUESTS ====================
def get_remaining_requests():
    return MAX_REQUESTS - request_count