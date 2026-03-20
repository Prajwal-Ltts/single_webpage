import streamlit as st
import base64
from pathlib import Path


class StreamLitUtils:

    @staticmethod
    def set_bg_from_local(image_path: str):
        img_bytes = Path(image_path).read_bytes()
        b64 = base64.b64encode(img_bytes).decode()
        st.markdown(
            f"""
            <style>
            .stApp {{
                background-image: url("data:image/png;base64,{b64}");
                background-size: cover;
                background-repeat: no-repeat;
                background-attachment: fixed;
                background-position: center;
            }}
            </style>
            """, unsafe_allow_html=True
        )

    @staticmethod
    def change_text_color(class_name: str, color: str):
        """
        Inject CSS to change text color for a given class name.

        Args:
            class_name (str): The CSS class name (e.g., 'st-emotion-cache-1jsf23j').
            color (str): The desired text color (e.g., 'white', '#FFFFFF', 'rgb(255,255,255)').
        """
        st.markdown(
            f"""
            <style>
            .{class_name} {{
                color: {color} !important;
            }}
            </style>
            """,
            unsafe_allow_html=True
        )

    @staticmethod
    def theme_change_text_color(class_name: str,
                                light_theme_color: str, dark_theme_color: str):
        """
        Inject CSS to change text color based on the active theme.
        """
        st.markdown(
            f"""
            <style>
            /* Default / Light Theme */
            .{class_name} {{
                color: {light_theme_color} !important;
            }}

            /* Dark Theme Media Query */
            @media (prefers-color-scheme: dark) {{
                .{class_name} {{
                    color: {dark_theme_color} !important;
                }}
            }}
            </style>
            """,
            unsafe_allow_html=True
        )
