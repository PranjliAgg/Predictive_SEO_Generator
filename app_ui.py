import streamlit as st
import requests

# Configure page to wide-screen mode to fit all columns simultaneously
st.set_page_config(page_title="Travel Revenue Control Center", layout="wide")

st.title("🧳 Unified Travel Content & Revenue Control Center")
st.caption("Manage AI generations, live traffic hooks, and machine learning predictions from a single dashboard.")
st.markdown("---")

# Establish split-screen grid layout (Column 1 is for inputs, Column 2 is for outputs)
col1, col2 = st.columns([1, 1.2], gap="large")

# ─────────────────────────────────────────────────────────────────────────────
# COLUMN 1: CONTROL INGESTION PANELS
# ─────────────────────────────────────────────────────────────────────────────
with col1:
    st.subheader("🛠️ Operations Cradle")
    
    # Block 1: The Content Generation Form
    with st.container(border=True):
        st.markdown("### ✍️ AI Content Pipeline")
        src = st.text_input("Source Departure City", "delhi").strip().lower()
        dest = st.text_input("Destination Arrival City", "mumbai").strip().lower()
        
        bypass_cache = st.checkbox("Force Fresh Scrape (Bypass Cache)", value=False)
        generate_btn = st.button("Run Research & Generate Copy", use_container_width=True)
    
    st.markdown(" ") # Spacer
    
    # Block 2: The Real-Time Parameter Modulation (Feeds the XGBoost Model)
    with st.container(border=True):
        st.markdown("### 🎛️ Pre-Publishing Strategy Tuner")
        st.caption("Adjust configuration features below to watch the ML model predict expected conversion returns instantly.")
        
        word_count = st.slider("Target Word Count", min_value=50, max_value=1500, value=350, step=50)
        title_length = st.slider("Title Character Length", min_value=10, max_value=100, value=60, step=1)
        meta_length = st.slider("Meta Description Length", min_value=50, max_value=250, value=150, step=5)
        price_delta = st.slider("Price Delta vs Competitors (INR)", min_value=-5000, max_value=5000, value=-250, step=50)
        
        # Derived values based on UI state
        has_price_data = 1 if price_delta != 0 else 0
        is_cheaper = 1 if price_delta < 0 else 0


# ─────────────────────────────────────────────────────────────────────────────
# COLUMN 2: REAL-TIME OBSERVATION ENGINE
# ─────────────────────────────────────────────────────────────────────────────
with col2:
    st.subheader("📊 Dynamic Engine Analytics")
    
    # Block 3: The Live Machine Learning Engine Readout (Updates dynamically)
    with st.container(border=True):
        st.markdown("### 🔮 XGBoost Revenue Target Forecast")
        
        # Package UI sliders into the JSON schema expected by /api/predict
        prediction_payload = {
            "word_count": int(word_count),
            "title_length": int(title_length),
            "meta_length": int(meta_length),
            "price_delta": float(price_delta),
            "has_price_data": int(has_price_data),
            "is_cheaper": int(is_cheaper)
        }
        
        try:
            # Fire an automated request to the live ML endpoint on port 8000
            response = requests.post("http://127.0.0.1:8000/api/predict", json=prediction_payload, timeout=10)
            
            if response.status_code == 200:
                score = response.json().get("predicted_value", 0.0)
                interpretation = response.json().get("interpretation", "")
                
                # Render a visual metrics card
                st.metric(label="Estimated Revenue Score (Per 100 Views)", value=f"₹{score:.2f}")
                st.info(f"**Model Insight:** {interpretation}")
            else:
                st.warning("⚠️ Prediction server returned an initialization error. Is the app model loaded?")
        except requests.exceptions.ConnectionError:
            st.error("❌ Cannot reach ML Inference Engine. Please verify Project 2 is serving on http://127.0.0.1:8000")

    st.markdown(" ") # Spacer

    # Block 4: The Live Document Workspace Previewer
    if generate_btn:
        import httpx
        
        st.markdown("#### Live Copywriting Output Workspace:")
        output_placeholder = st.empty()
        accumulated_text = ""
        
        generation_payload = {
            "source": src,
            "destination": dest,
            "force_refresh": bypass_cache,
            "max_words": int(word_count)
        }
        
        try:
            current_event_type = None
            with httpx.stream("POST", "http://127.0.0.1:8000/api/generate", json=generation_payload, timeout=60.0) as r:
                if r.status_code == 200:
                    for line in r.iter_lines():
                        # Track event type mutations
                        if line.startswith("event: "):
                            current_event_type = line.replace("event: ", "").strip()
                        
                        elif line.startswith("data: ") and current_event_type == "content":
                            token = line.replace("data: ", "")
                            accumulated_text += token
                            # Render text dynamically on screen
                            output_placeholder.markdown(accumulated_text + "▌")
                            
                    output_placeholder.markdown(accumulated_text)
                    st.success(f"✓ Pipeline execution complete for route: {src}_{dest}!")
                else:
                    st.error(f"Server error code: {r.status_code}")
        except Exception as e:
            st.error(f"Streaming link disconnected: {e}")