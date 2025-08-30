import streamlit as st

st.set_page_config(page_title="My Streamlit App", layout="centered")

st.title("🚀 Welcome to My New Streamlit Project")
name = st.text_input("Enter your name")
if name:
    st.success(f"Hello, {name}! 👋")
else:
    st.info("Please enter your name above.")
