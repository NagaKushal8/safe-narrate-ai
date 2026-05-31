"""
Simple Streamlit App for AI Storytelling Assistant
Lightweight chat interface for interactive storytelling
"""

import streamlit as st
import sys
import os
import config
from main import build_graph

# Fix Unicode encoding for Windows
if sys.platform == 'win32':
    os.system('chcp 65001 > nul')
    # Ensure stdout uses UTF-8
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8')

# Page config
st.set_page_config(
    page_title="AI Storytelling Assistant",
    page_icon="📚",
    layout="centered"
)

# Custom CSS for better UI
st.markdown("""
    <style>
    .stApp {
        max-width: 800px;
        margin: 0 auto;
    }
    .chat-message {
        padding: 1rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
        display: flex;
        flex-direction: column;
    }
    .user-message {
        background-color: #e3f2fd;
        align-items: flex-end;
    }
    .assistant-message {
        background-color: #f5f5f5;
        align-items: flex-start;
    }
    </style>
""", unsafe_allow_html=True)

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []

try:
    if config.OPENAI_API_KEY:
        import importlib
        importlib.reload(config)
        from main import build_graph
        st.session_state.app = build_graph()
    else:
        st.session_state.app = None
except Exception as e:
    st.error(f"Failed to initialize app: {e}")
    st.session_state.app = None

# Header
st.title("AI Storytelling Assistant")
st.markdown("*Ask for a story or just chat with me!*")
st.divider()


if not config.OPENAI_API_KEY:
    st.error(" No API key found! Please set the OPENAI_API_KEY environment variable.")
    st.stop()

# Display chat history
for message in st.session_state.messages:
    role = message["role"]
    content = message["content"]
    
    if role == "user":
        with st.chat_message("user", avatar="👤"):
            st.write(content)
    else:
        with st.chat_message("assistant", avatar="🤖"):
            st.write(content)

# Chat input
user_input = st.chat_input("Type your message here...")

if user_input:
    # Add user message to chat
    st.session_state.messages.append({"role": "user", "content": user_input})
    
    # Display user message
    with st.chat_message("user", avatar="👤"):
        st.write(user_input)
    
    # Show loading spinner
    with st.chat_message("assistant", avatar="🤖"):
        with st.spinner("Thinking..."):
            # Create initial state
            initial_state = {
                "messages": st.session_state.messages.copy(),
                "user_input": user_input,
                "intent": "",
                "story_plan": {},
                "story_draft": "",
                "judge_feedback": "",
                "revision_count": 0,
                "final_story": ""
            }
            
            # Run the graph
            graph_config = {"configurable": {"thread_id": "streamlit_session"}}
            
            try:
                import io
                from contextlib import redirect_stdout, redirect_stderr
                
                f_out = io.StringIO()
                f_err = io.StringIO()
                
                with redirect_stdout(f_out), redirect_stderr(f_err):
                    result = st.session_state.app.invoke(initial_state, graph_config)
                
                response = result.get("final_story", "I couldn't generate a response.")
                st.write(response)            
                st.session_state.messages.append({"role": "assistant", "content": response})
                
            except Exception as e:
                error_msg = f"Sorry, I encountered an error. Please try again."
                st.error(error_msg)
                st.caption(f"Technical details: {str(e)}")
                st.session_state.messages.append({"role": "assistant", "content": error_msg})

# Sidebar with info
with st.sidebar:
    st.header(" About")
    st.write("This AI assistant can:")
    st.write("-  Tell personalized stories")
    st.write("-  Have friendly conversations")
    st.write("-  Adapt to age & preferences")
    st.write("-  Generate Safe content ")
    
    st.divider()
    
    # Profile settings
    st.header(" Current Defaults")
    st.write(f"**Age:** {config.PROFILE['age']} years")
    st.write(f"**Name:** {config.PROFILE['name']}")
    st.write(f"**Length:** {config.PROFILE['length']} tokens")
    st.caption("*Edit config.py to change defaults*")

    st.divider()

    st.caption("*If the app gives errors generating stories, please reload and try again.*")
