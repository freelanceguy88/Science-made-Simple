import os

import streamlit as st
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

# ---------- Page setup ----------
st.set_page_config(page_title="Science Made Simple", page_icon="🔬", layout="centered")

# Models available on Groq's free tier (check console.groq.com/docs/models for updates)
FREE_MODELS = {
    "Llama 3.3 70B (smarter)": "llama-3.3-70b-versatile",
    "Llama 3.1 8B (faster)": "llama-3.1-8b-instant",
}

LEVELS = {
    "Kid (age 8-10)": "a curious 9-year-old. Use very simple words, fun comparisons, and short sentences.",
    "Teen (age 13-16)": "a high-school student. Use clear language and introduce key terms with brief definitions.",
    "Adult beginner": "an adult with no science background. Be clear, friendly, and avoid jargon.",
    "Advanced": "someone with a science background. Be precise and include deeper detail.",
}

MODES = {
    "Explain it": "Explain the topic clearly with a short intro, the core idea, and a real-life example.",
    "Analogy": "Explain the topic using 2-3 creative everyday analogies.",
    "Quiz me": "Create a 5-question multiple-choice quiz on the topic with the answers listed at the end.",
    "Fun facts": "Share 5 surprising, accurate fun facts about the topic.",
}


def build_system_prompt(level_desc: str, mode_desc: str) -> str:
    return (
        "You are 'Science Made Simple', a friendly and accurate science teacher. "
        f"Your audience is {level_desc} "
        f"Task: {mode_desc} "
        "Use Markdown formatting. Be accurate; if you are unsure, say so. "
        "If the question is not about science, politely steer the user back to science."
    )


def get_client(api_key: str) -> Groq:
    return Groq(api_key=api_key)


# ---------- Sidebar ----------
with st.sidebar:
    st.header("⚙️ Settings")
    api_key = st.text_input(
        "Groq API key",
        value=os.getenv("GROQ_API_KEY", ""),
        type="password",
        help="Get a free key at https://console.groq.com/keys",
    )
    model_label = st.selectbox("Model", list(FREE_MODELS.keys()))
    level = st.selectbox("Explain it like I'm...", list(LEVELS.keys()), index=1)
    mode = st.radio("Mode", list(MODES.keys()))
    temperature = st.slider("Creativity", 0.0, 1.0, 0.5, 0.1)
    if st.button("🗑️ Clear chat"):
        st.session_state.messages = []
        st.rerun()

# ---------- Main UI ----------
st.title("🔬 Science Made Simple")
st.caption("Ask about any science topic and get an explanation that fits you.")

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("e.g. How do black holes form?")

if prompt:
    if not api_key:
        st.error("Please enter your Groq API key in the sidebar.")
        st.stop()

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    system_prompt = build_system_prompt(LEVELS[level], MODES[mode])
    api_messages = [{"role": "system", "content": system_prompt}] + st.session_state.messages

    with st.chat_message("assistant"):
        try:
            client = get_client(api_key)
            stream = client.chat.completions.create(
                model=FREE_MODELS[model_label],
                messages=api_messages,
                temperature=temperature,
                max_tokens=1024,
                stream=True,
            )

            def token_generator():
                for chunk in stream:
                    delta = chunk.choices[0].delta.content
                    if delta:
                        yield delta

            reply = st.write_stream(token_generator())
            st.session_state.messages.append({"role": "assistant", "content": reply})
        except Exception as e:
            st.error(f"Something went wrong: {e}")
