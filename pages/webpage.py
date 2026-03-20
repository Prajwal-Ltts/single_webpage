import io
import concurrent.futures
from datetime import datetime
import streamlit as st
from openai import OpenAI
# import pd
import textwrap
from typing import List, Tuple
import streamlit.components.v1 as components
from web_utils.markdowns import *
from ui_utils import StreamLitUtils
import pandas
from PyPDF2 import PdfReader
from web_utils.utils import *
from web_data.prompts import *
from azure_model import *
import os
import sys
import subprocess
from pathlib import Path

def webpage_ui():
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    print(project_root, "sfasdasf")
    # project_root is "C:\Users\40038353\Downloads\GUI_builder\ui_sandbox"
    st.markdown("""
        <style>
        /* Target the label container inside Streamlit widgets */
        .st-emotion-cache-jula24 p {
            font-size: 24px !important;
            font-weight: bold;
        }
        </style>
        """, unsafe_allow_html=True)

    st.markdown("""
        <style>
        /* 1. Sidebar Background & Basic Styling */
        [data-testid="stSidebar"] {
          background: #214462;
        }
        [data-testid="stSidebar"] * {
          color: #E6E8F2 !important;
        }

        /* 2. Style each Radio Label (The Container) */
        [data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] > label {
          border-radius: 12px;
          padding: 10px 14px;
          margin-bottom: 4px;
          transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1); /* Smooth easing */
          background: rgba(255, 255, 255, 0.03); /* Glassmorphism base */
          border: 1px solid transparent;
          cursor: pointer;
        }

        /* 3. Hover Animation: Scale & Lift */
        [data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] > label:hover {
          background: rgba(21, 28, 46, 0.6);
          transform: translateX(5px) scale(1.02); /* Slides right and grows */
          border: 1px solid rgba(255, 255, 255, 0.1);
          box-shadow: 0px 4px 15px rgba(0, 0, 0, 0.2);
        }

        /* 4. Selected State Animation */
        [data-testid="stSidebar"] [data-testid="stRadio"] input[type="radio"]:checked + div {
          background: linear-gradient(90deg, #7b91a5 0%, #24314F 100%) !important;
          border-radius: 10px;
          padding: 5px;
          animation: fadeInSlide 0.4s ease-out; /* Slide-in effect */
        }

        /* 5. Click/Active "Bounce" Effect */
        [data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] > label:active {
          transform: scale(0.95); /* Shrinks slightly when clicked */
        }

        /* 6. Typography Styling */
        [data-testid="stSidebar"] [data-testid="stRadio"] input[type="radio"]:checked + div p {
          color: #FFFFFF !important;
          font-weight: 700;
          letter-spacing: 0.5px;
        }

        [data-testid="stSidebar"] [data-testid="stRadio"] input[type="radio"] + div p {
          color: #C5C9E0 !important;
          transition: color 0.3s ease;
        }

        /* Keyframes for the Slide-in Animation */
        @keyframes fadeInSlide {
          from {
            opacity: 0;
            transform: translateX(-10px);
          }
          to {
            opacity: 1;
            transform: translateX(0);
          }
        }

        /* Hide the default radio circle for a modern "Button" look */
        [data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] input[type="radio"] {
          display: none;
        }
        </style>
        """, unsafe_allow_html=True)

    page = st.sidebar.radio(
        "Navigate",
        [
            "Build Test Matrix",
            "Fetch Locators",
            "Generate Test Script",
            "Run your Test Suites"
        ]
    )

    # StreamLitUtils.set_bg_from_local("ui_sandbox/assets/1000229226.jpg")
    st.set_page_config(page_title="LTTS Web TESTING", layout="wide")
    StreamLitUtils.set_bg_from_local(r"assests/background.png")
    StreamLitUtils.change_text_color("st-emotion-cache-1pg8jlr", "white")
    StreamLitUtils.change_text_color("st-emotion-cache-pk3c77", "white")
    StreamLitUtils.change_text_color("st-emotion-cache-1jsf23j", "white")

    def add_top_right_logo(png_file):
        # Convert local image to base64 to ensure it loads correctly
        with open(png_file, "rb") as f:
            data = base64.b64encode(f.read()).decode("utf-8")

        st.markdown(
            f"""
            <style>
            .top-right-logo {{
                position: fixed;
                top: 70px;       /* Increase this value (e.g., 60px or 80px) to move it lower */
                right: 20px;     /* Adjust this to move it further from the right edge */
                width: 500px;    /* Adjust size if needed */
                z-index: 1000;   /* Keeps it on top of other elements */
            }}
            </style>
            <img src="web_data:image/png;base64,{data}" class="top-right-logo">
            """,
            unsafe_allow_html=True
        )

    st.header("Web Test Automation by GenAI")
    # Use your PNG file path here
    add_top_right_logo(r"assests\rect_lnt_logo.png")

    if page == "Build Test Matrix":

        # Requirement (keep only the widget label so help tooltip shows and there's no duplication)
        uploaded_file = st.file_uploader(
            "Upload your Requirement :red[*]",
            # visible label; plain asterisk since label doesn't support color/markdown
            type=["docx", "csv"]
        )

        # Sample Test Matrix (optional)
        uploaded_sample_matrix = st.file_uploader(
            "Upload Sample Test Matrix (CSV)",
            type=["csv"]
        )

        # Two columns: Project Info and Images
        col1, col2 = st.columns(2)

        with col1:
            uploaded_user_manual = st.file_uploader(
                "Upload Project Info (PDF/DOCX)",
                type=["pdf", "docx"]
            )

        with col2:
            uploaded_image_files = st.file_uploader(
                "Choose image files (PNG/JPG/JPEG)",
                type=["png", "jpg", "jpeg"],
                accept_multiple_files=True
            )

        # Additional comments
        matrix_user_prompt = st.text_input(
            "Additional User Comments",
            placeholder="e.g., Add-on instructions"
        )

        # buckets for temp paths to cleanup after download
        temp_paths_to_delete = []
        saved_image_paths = []

        extracted_text = ""
        issue_description_map = {}
        issue_key = ""
        doc_text = ""  # from project info (optional)
        manual_details = ""  # analysis from project info (optional)
        image_info = ""  # analysis from images (optional)
        response_img_list = []
        image_folder = os.path.join(project_root, "web_data", "UI_Images")

        # --- Requirement CSV branch (Jira export) ---
        if uploaded_file and uploaded_file.type == "csv":
            df_req = pandas.read_csv(uploaded_file)
            if "Issue key" in df_req.columns and "Description" in df_req.columns:
                issue_description_map = dict(zip(df_req['Issue key'], df_req['Description']))
                issue_key = st.text_input("Provide Issue Key", placeholder="Ex:TOLBRACE-66")
            else:
                st.warning("Uploaded requirement CSV must contain 'Issue key' and 'Description' columns.")

        # --- Requirement DOCX branch (store as temp like before) ---
        if uploaded_file and uploaded_file.type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            temp_dir = os.path.join(project_root, "web_data")
            os.makedirs(temp_dir, exist_ok=True)
            temp_docx_path = os.path.join(temp_dir, "temp_uploaded.docx")

            with open(temp_docx_path, "wb") as f:
                f.write(uploaded_file.read())
            temp_paths_to_delete.append(temp_docx_path)

            sections = extract_sections_from_docx(temp_docx_path)
            st.success("✅ Extracted Requirements from Jira_Document")
            extracted_text = "\n".join(sections.get("Description", []))

        # ---- Optional Sample Matrix Reference ----
        reference_csv_text = None
        if uploaded_sample_matrix is not None:
            temp_dir = os.path.join(project_root, "web_data")
            os.makedirs(temp_dir, exist_ok=True)
            temp_matrix_path = os.path.join(temp_dir, "temp_matrix.csv")

            with open(temp_matrix_path, "wb") as f:
                f.write(uploaded_sample_matrix.getvalue())
            temp_paths_to_delete.append(temp_matrix_path)

            try:
                reference_csv_text = uploaded_sample_matrix.getvalue().decode("utf-8")
                st.info("Using your uploaded Sample Test Matrix as the template (columns/order).")
            except Exception:
                st.warning("Could not decode uploaded sample CSV as UTF-8; falling back to default reference.")

        # ---- Optional Project Info: persist & parse if present ----
        temp_project_info_path = None
        if uploaded_user_manual:
            temp_dir = os.path.join(project_root, "web_data")
            os.makedirs(temp_dir, exist_ok=True)

            if uploaded_user_manual.name.lower().endswith(".pdf"):
                temp_project_info_path = os.path.join(temp_dir, "temp_project_info.pdf")
            else:
                temp_project_info_path = os.path.join(temp_dir, "temp_project_info.docx")

            with open(temp_project_info_path, "wb") as f:
                f.write(uploaded_user_manual.getbuffer())
            temp_paths_to_delete.append(temp_project_info_path)

            # Parse from disk
            if temp_project_info_path.endswith(".pdf"):
                with open(temp_project_info_path, "rb") as fh:
                    reader = PdfReader(fh)
                    for page_ in reader.pages:
                        doc_text += page_.extract_text() or ""
            else:
                doc = Document(temp_project_info_path)
                for para in doc.paragraphs:
                    doc_text += para.text + "\n"

        # ---- Create Matrix ----
        if st.button("Create Matrix"):
            # Enforce Requirement only (mandatory)
            if uploaded_file is None:
                st.markdown("""
                                        <div style="
                                            padding: 12px 18px;
                                            background-color: #eef2f7;
                                            border-left: 4px solid #3b82f6;
                                            border-radius: 6px;
                                            font-size: 15px;
                                            color: #0f172a;
                                        ">
                                            <strong>Requirement file is mandatory.</strong>

                                        Please upload a DOCX or CSV <strong>Requirement </strong>file.
                                        </div>
                                        """, unsafe_allow_html=True)
                # st.error("Requirement file is mandatory. Please upload a DOCX or CSV requirement file.")
                st.stop()

            with st.spinner("I'm Working on Test Matrix..."):
                # Build the generator prompt with either the uploaded sample CSV or default
                gen_matrix_prompt_text = matrix_prompt(reference_csv_text=reference_csv_text)

                # ----------- Optional Project Images -----------
                if uploaded_image_files:
                    os.makedirs(image_folder, exist_ok=True)

                    def process_image(img):
                        img_path = os.path.join(image_folder, img.name)
                        if os.path.isfile(img_path):
                            os.remove(img_path)
                        with open(img_path, "wb") as f:
                            f.write(img.getbuffer())
                        saved_image_paths.append(img_path)  # mark for cleanup
                        result_img = azure_image_pipeline(img_path, img_prompt)
                        return img.name, img, result_img

                    with st.spinner("Analyzing Project Images..."):
                        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
                            futures = [executor.submit(process_image, img) for img in uploaded_image_files]
                            for future in concurrent.futures.as_completed(futures):
                                try:
                                    time.sleep(0.4)
                                    img_name, img, result = future.result()
                                    response_img_list.append(result)
                                except Exception as e:
                                    st.error(f"❌ Error processing image: {e}")

                    img_info_prompt = f"{img_data_prompt}\n {response_img_list}"
                    image_info = azure_pipeline(img_info_prompt, project_details=None)

                # ----------- Optional Project Info Analysis -----------
                manual_details = ""
                if doc_text.strip():
                    with st.spinner("Analyzing Project Info Document...."):
                        prompt = f"""
                        Project User Document: {doc_text}
                        Analyze the following project details and extract all information required for creating automated test scenarios. Provide the output in a structured format with the following sections:
                        1. **Navigation Flow**: List all pages and transitions (e.g., Login → Homepage → Project View).
                        2. **UI Elements**: For each page, list all interactive components (buttons, dropdowns, links, text fields, icons).
                        3. **Functional Actions**: Describe what each element does (e.g., Log In button → navigates to Homepage).
                        4. **Validation Rules**: Include constraints (e.g., email format, file upload size/type).
                        Note: Provide (20-25 lines) mainly required info, further it can useful for designing detailed test steps.
                        """
                        manual_details = azure_pipeline(prompt, project_details=None)

                # ----------- Requirements -----------
                if uploaded_file and uploaded_file.type == "text/csv":
                    description = issue_description_map.get(issue_key, "Issue key not found")
                    full_prompt = f"""
                    REQUIREMENTS: Description for issue_key: {issue_key}
                    {description}
                    User_Comment: {matrix_user_prompt}
                    {gen_matrix_prompt_text}
                    """
                elif uploaded_file and uploaded_file.type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
                    full_prompt = f"""
                    REQUIREMENTS:
                    {extracted_text}
                    User_Comment: {matrix_user_prompt}
                    {gen_matrix_prompt_text}
                    """
                else:
                    st.error("Unsupported requirement file type.")
                    st.stop()

                # Combine optional insights for the model
                project_info = (manual_details or "") + (image_info or "")

                # Debug logs (optional)
                print("Full Prompt : ", full_prompt)
                print("Project_Details", project_info if project_info else "None")

                # ----------- Invoke the model -----------
                test_matrix_response = azure_pipeline(full_prompt, project_details=project_info or None)

                # Strip backticks if model returned fenced code
                if test_matrix_response[:3] == "```":
                    test_matrix_response = extract_data_type_from_prompt(test_matrix_response, "csv")

                print("test_matrix_response : ", test_matrix_response)

                # In-memory bytes for download
                csv_data = io.BytesIO(test_matrix_response.encode("utf-8"))
                csv_data.seek(0)

                # Preview summaries (2nd column)
                df_preview = pandas.read_csv(csv_data, engine="python", on_bad_lines="skip")
                second_col = df_preview.columns[1]
                summary_list = [val for val in df_preview[second_col].fillna("").astype(str).tolist() if
                                val.strip() != ""]
                st.markdown(f"### 🔎 Test Matrix : '{second_col}'")
                for i in summary_list:
                    st.code(i)

                # ------- Cleanup handler -------
                def _cleanup_temp_files(paths, images):
                    for p in paths:
                        try:
                            if p and os.path.exists(p):
                                os.remove(p)
                        except Exception:
                            pass
                    for img_p in images:
                        try:
                            if img_p and os.path.exists(img_p):
                                # Remove image files
                                os.remove(img_p)
                        except Exception:
                            pass

                st.text("Download Matrix here")
                st.download_button(
                    label="📥 Download Test Matrix",
                    data=csv_data,
                    file_name="Test_matrix.csv",
                    mime="text/csv",
                    on_click=_cleanup_temp_files,
                    args=(temp_paths_to_delete, saved_image_paths)
                )

                st.success("This matrix is AI-assisted and may require manual refinement for optimal accuracy!")

    # ------------------------------- Upload Test Matrix and Create Code ------------------------------- #
    elif page == "Fetch Locators":

        # ---------- Header ----------
        st.markdown("""
        ## Web Locator Extraction by GenAI
        Attach a target webpage URL and generate structured, automation‑ready locators.
        """)

        # ---------- Inputs / Paths ----------
        url = st.text_input("Provide the URL", placeholder="https://example.com")

        st.markdown("### UI Element Locator Generator")

        csv_file = r"web_data\extracted_elements.csv"
        fetched_ini_file = r"web_data\fetched_locators.ini"
        json_file = r"web_data/all_locators.json"

        # ---------- Buttons Row (clean layout) ----------
        col1, col2, col3 = st.columns([1, 1, 1])

        with col1:
            if st.button("Fetch Locators", use_container_width=True):
                def launch_capture_browser(_url: str):
                    script = os.path.join(project_root, "web_utils", "fetch_locators.py")
                    # Start a new process whose main thread will host the GUI loop.
                    subprocess.Popen([sys.executable, str(script), _url])

                launch_capture_browser(url)

        with col2:

            if st.button("Download JSON", use_container_width=True):
                try:
                    if not os.path.exists(json_file):

                        st.markdown("""
                        <div style="
                            padding: 12px 18px;
                            background-color: #eef2f7;
                            border-left: 4px solid #3b82f6;
                            border-radius: 6px;
                            font-size: 15px;
                            color: #0f172a;
                        ">
                            <strong>JSON file not found.</strong>

                        To download your JSON, first capture locators from the target webpage using the <strong>Fetch Locators</strong> tool.
                        </div>
                        """, unsafe_allow_html=True)
                    else:
                        # 1) Read JSON bytes and encode to base64 for a web_data-URL download
                        with open(json_file, "rb") as f:
                            json_bytes = f.read()
                        b64 = base64.b64encode(json_bytes).decode("utf-8")

                        # 2) Immediately delete the file from the project (bytes are already loaded)
                        try:
                            os.remove(json_file)
                            # Subtle success card
                            st.markdown("""
                            <div style="
                                padding: 12px 18px;
                                background-color: #ecfdf5;
                                border-left: 4px solid #10b981;
                                border-radius: 6px;
                                font-size: 15px;
                                color: #064e3b;
                            ">
                                <strong>Download started.</strong> The JSON file has been removed from your project.
                            </div>
                            """, unsafe_allow_html=True)
                        except Exception as del_err:
                            st.markdown(f"""
                            <div style="
                                padding: 12px 18px;
                                background-color: #fffbeb;
                                border-left: 4px solid #f59e0b;
                                border-radius: 6px;
                                font-size: 15px;
                                color: #78350f;
                            ">
                                <strong>Download started.</strong> But the file could not be deleted: {del_err}
                            </div>
                            """, unsafe_allow_html=True)

                        # 3) Render a hidden <a download> that auto-clicks itself to trigger the browser download
                        file_name = "all_locators.json"
                        mime = "application/json"
                        html = f"""
                            <a id="__auto_dl" href="web_data:{mime};base64,{b64}" download="{file_name}" style="display:none;"></a>
                            <script>
                                const a = document.getElementById("__auto_dl");
                                if (a) a.click();
                            </script>
                        """
                        components.html(html, height=0)  # hidden, no UI footprint

                except Exception as e:
                    st.error(f"Error during JSON download: {e}")

        # ---------- Result area (put this BEFORE the View Locators button block) ----------
        # This ensures the output appears BELOW the buttons in a big dedicated area
        result_area = st.container()
        st.write("")  # spacing under buttons

        with col3:
            if st.button("View Locators", use_container_width=True):
                with st.spinner("📄 Locator Definitions Viewer"):
                    # Convert INI -> CSV
                    extract_locators_to_csv(fetched_ini_file, csv_file)

                    # Render the result in the full-width container BELOW the buttons
                    with result_area:
                        try:
                            import pandas as pd

                            df = pd.read_csv(csv_file)

                            # -------- CLEAN THE DATAFRAME (remove blank rows) --------
                            df.columns = [c.strip() for c in df.columns]
                            df = df.applymap(lambda x: x.strip() if isinstance(x, str) else x)
                            df = df.replace(
                                {r'^\s*$': pd.NA, "None": pd.NA, "none": pd.NA, "NULL": pd.NA, "null": pd.NA},
                                regex=True
                            )
                            key_cols = [c for c in ["PageName", "ElementName", "LocatorType", "LocatorValue"] if
                                        c in df.columns]
                            if key_cols:
                                df = df.dropna(subset=key_cols, how="all").drop_duplicates(subset=key_cols,
                                                                                           keep="first")
                            else:
                                df = df.dropna(how="all")
                            df = df.reset_index(drop=True)

                            # -------- Success message --------
                            st.markdown("""
                            <div style="
                                padding: 12px 18px;
                                background-color: #ecfdf5;
                                border-left: 4px solid #10b981;
                                border-radius: 6px;
                                font-size: 15px;
                                color: #064e3b;
                                margin-top: 8px;
                                margin-bottom: 10px;
                            ">
                                <strong>Locators loaded successfully.</strong>
                            </div>
                            """, unsafe_allow_html=True)

                            if not df.empty:
                                # Prefer column order
                                desired = [c for c in ["PageName", "ElementName", "LocatorType", "LocatorValue"] if
                                           c in df.columns]
                                df = df[desired + [c for c in df.columns if c not in desired]]

                                # Dynamic height to avoid big empty area
                                row_h, header_h, padding = 38, 42, 20
                                n = len(df)
                                auto_height = header_h + (n * row_h) + padding
                                min_h, max_h = 240, 680  # allow taller if needed
                                height = max(min_h, min(auto_height, max_h))

                                # (Optional) Make wide columns wider
                                try:
                                    # 1) CSS: style the tooltip (works with st.data_editor)
                                    st.markdown("""
                                    <style>
                                    /* Base Web tooltip styling (used by st.data_editor) */
                                    div[web_data-baseweb="tooltip"] {
                                      z-index: 9999;
                                    }
                                    div[web_data-baseweb="tooltip"] > div {
                                      background: #111827 !important;   /* dark bg */
                                      color: #F9FAFB !important;         /* light text */
                                      border-radius: 6px !important;
                                      padding: 8px 10px !important;
                                      font-size: 13px !important;
                                      box-shadow: 0 8px 24px rgba(0,0,0,0.18);
                                    }
                                    </style>
                                    """, unsafe_allow_html=True)

                                    # 2) Render your table with st.data_editor instead of st.dataframe
                                    st.data_editor(
                                        df,
                                        use_container_width=True,
                                        height=height,  # your dynamic or fixed height
                                        disabled=True,  # makes it read-only (like dataframe)
                                        hide_index=True,  # Streamlit >= 1.31
                                        column_config={
                                            "PageName": st.column_config.TextColumn(width="small"),
                                            "ElementName": st.column_config.TextColumn(width="medium"),
                                            "LocatorType": st.column_config.TextColumn(width="small"),
                                            "LocatorValue": st.column_config.TextColumn(width="large"),
                                        },
                                    )
                                except TypeError:
                                    # For older Streamlit versions without hide_index/column_config
                                    st.dataframe(df, use_container_width=True, height=height)
                            else:
                                st.markdown("""
                                <div style="
                                    padding: 12px 18px;
                                    background-color: #fffbeb;
                                    border-left: 4px solid #f59e0b;
                                    border-radius: 6px;
                                    font-size: 15px;
                                    color: #78350f;
                                    margin-top: 8px;
                                ">
                                    <strong>No valid rows to display.</strong> The file contained only empty rows after cleaning.
                                </div>
                                """, unsafe_allow_html=True)

                        except FileNotFoundError:
                            st.markdown("""
                            <div style="
                                padding: 12px 18px;
                                background-color: #fdecea;
                                border-left: 4px solid #d93025;
                                border-radius: 6px;
                                font-size: 15px;
                                color: #5f1a17;
                                margin-top: 8px;
                            ">
                                <strong>CSV not found.</strong> Please fetch locators and try again.
                            </div>
                            """, unsafe_allow_html=True)

                        except Exception as e:
                            st.markdown(f"""
                            <div style="
                                padding: 12px 18px;
                                background-color: #fffbeb;
                                border-left: 4px solid #f59e0b;
                                border-radius: 6px;
                                font-size: 15px;
                                color: #78350f;
                                margin-top: 8px;
                            ">
                                <strong>Error loading CSV:</strong> {str(e)}
                            </div>
                            """, unsafe_allow_html=True)


    elif page == "Generate Test Script":
        st.write("Attach your Test Matrix and Web Locators here below !!")
        # Target URL (you referenced {url} in the prompt but it wasn't defined)
        url = st.text_input("Target URL", placeholder="https://example.com")
        # Side-by-side file uploaders
        col1, col2 = st.columns(2)
        with col1:
            matrix_uploaded_file = st.file_uploader("📂 Upload Test Matrix Here", type=["csv"])
        with col2:
            web_elements_uploaded_file = st.file_uploader("📂 Upload Web Locators Here", type=["json", "csv"],
                                                          accept_multiple_files=True,
                                                          key="CSV/JSON Uploader")

        # --- Selections driven by api_markdown (WEB category) ---
        web_languages = all_supported_languages("web")
        selected_language = st.selectbox("Select Language", web_languages)
        # Test runner / framework (pytest, unittest, robot, behave, etc.)
        selected_framework = st.selectbox(
            "Select Test Framework (Runner)",
            get_test_runners("web", selected_language)
        )
        # Automation tool / engine (Selenium, Playwright, Cypress, etc. by language)

        selected_engine = st.selectbox(
            "Select Automation Tool / Driver",
            get_automation_engines("web", selected_language)
        )

        user_comments = st.text_input('User Comment', placeholder='Describe Automation prerequisites here')
        # Button to trigger script generation

        if st.button("Generate Script"):
            # Validate inputs

            if not matrix_uploaded_file:
                st.error("❌ Please upload the Test Matrix CSV file.")
                st.stop()

            if not web_elements_uploaded_file:
                st.error("❌ Please upload the Web Elements JSON or CSV file.")
                st.stop()

            if not url.strip():
                st.error("❌ Please provide the Target URL.")
                st.stop()

            csv_text = matrix_uploaded_file.getvalue().decode("utf-8")

            file_as_string = " "
            for file in web_elements_uploaded_file:

                # Read the file's bytes, decode to string, and add to our list
                # .decode("utf-8") is standard for most JSON and CSV files
                if file.name.endswith('.json'):
                    add_prompt = """ The provide json web_data is in TOON structure, please keep this in memory.
                    key value pairs like this into the TOON structure:
                                      {
                                        "u": "<url>",
                                        "e": [
                                          {
                                            "t": "<tag>",
                                            "s": 1|0,               # enabled state: 1 (enabled) / 0 (disabled)
                                            "l": [ [strategy, value], ... up to 3 ],
                                            // optional short keys (only if present)
                                            "i": "<id>",
                                            "n": "<name>",
                                            "x": "<text>",
                                            "r": "<role>"
                                          },
                                          ...
                                        ]
                                      }
                    """
                    file_as_string = add_prompt + file.getvalue().decode("utf-8")
                else:
                    file_as_string = (
                            "Analyze this text web_data which is in csv format and save this in memory, contains locators with element name "
                            """ Choose the best option based on stability, readability, and resistance to UI layout changes.
                                  Output a Python-style page object variable in this format:
                                  Note : Just Only provide xpath/css/web-element not explanation or other info.
                                  which can be stored in the variable for future use of webelements for automation
                                  And response should be like first locator name and locator.
                                  example : (By.ID, 'locator_id'), (By.XPATH, 'locator_xpath'),(By.CSS_SELECTOR, 'locator_cssname').. etc"""
                            + file.getvalue().decode("utf-8"))

            with st.spinner("I'm Working on the Script..."):
                # Keep your prompt EXACT; inject "framework with engine" only

                framework_for_prompt = f"{selected_framework} with {selected_engine}"
                full_prompt = f"""

                            Generate a **{selected_language} {framework_for_prompt}** script for the following scenario.
                            **Role:** QA Automation Tester  
                            **Checklist:**  
                            - Launch WebDriver and ensure visible automation.  
                            - Use structured logging for debugging also information in the file ./loggers.log as a File Handler in configuration. 
                            - Use proper wait time logic for elements to visible. 
                            - Maintain reusable, modular functions.  
                            - Apply best practices for assertions and validations and Shared fixtures and hooks.  
                            **Test Scenario:** CSV_Data\n{csv_text}\n 
                            **Target URL:** {url}  
                            ** User Comments ** : {user_comments}
                            **Important:**  
                                - Utilize necessary elements **only** from `{file_as_string}` dynamically.  
                                - Ensure code readability and industry standards in single file.
                            """

                # Call your LLM pipeline

                response_script = azure_pipeline(full_prompt, project_details=None)
                # Resolve extension + mime + effective_kind using api_markdown

                ext, mime, effective_kind = resolve_extension_and_mime(

                    language=selected_language,
                    test_runner=selected_framework,
                    engine=selected_engine,
                    category="web",

                )

                # Extract the code from the model output

                # NOTE: effective_kind may be 'python', 'javascript', 'typescript', 'java', 'csharp', 'robot', 'feature', etc.

                write_script = extract_code(response_script, effective_kind)
                # Save + show + download
                script_path = f"web_data/test_web{ext}"
                st.subheader("📝 Let's work on the script")
                with st.expander("Click here to see What I brought you"):
                    st.text(f"I've written your script in this path {script_path}")
                    st.code(write_script)
                with open(script_path, 'w', encoding='utf-8') as f:
                    f.write(write_script)
                st.download_button(
                    label="Download Test Script",
                    data=write_script,
                    file_name=f"test_web{ext}",
                    mime=mime
                )

            st.success("This Script is AI-assisted and may require manual refinement for optimal accuracy.")
            # At the top of your file (ensure api_markdown is importable)

    elif page == "Run your Test Suites":

        # --- Session state defaults (idempotent) ---
        for k, v in {
            "reports_ready": False,
            "allure_zip_bytes": None,
            "robot_zip_bytes": None,
            "ts_label": None,
            "allure_report_url": None,
            "robot_report_url": None,  # NEW
        }.items():
            st.session_state.setdefault(k, v)

        # --- Existing Pytest UI remains ---
        st.write("Generates Allure and Robot HTML Reports !!")

        script = st.file_uploader(
            "Upload Test Script Here",
            type=["py", "robot", "java", "csharp", "typescript", "javascript", "ruby", "go"]
        )

        if script is not None:
            # Read file (robust decode)
            raw_bytes = script.getvalue()
            try:
                test_script = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                test_script = raw_bytes.decode("latin-1")

            st.success("✅ File uploaded successfully!")

            # --- Resolve project_root safely ---
            try:
                project_root = Path(project_root).resolve()  # if already set elsewhere
            except Exception:
                try:
                    # Typically: <repo> / pages / your_file.py  -> go up one level to repo root
                    project_root = Path(__file__).resolve().parents[1]
                except Exception:
                    project_root = Path.cwd()

            # --- Persist uploaded file under project_root ---
            file_extension = Path(script.name).suffix
            test_script_rel = Path("web_data") / f"test_placeholder_script{file_extension}"
            test_script_path = project_root / test_script_rel
            test_script_path.parent.mkdir(parents=True, exist_ok=True)
            test_script_path.write_text(test_script, encoding="utf-8")

            # --- Button Styling ---
            st.markdown(
                """
                <style>
                    div.stButton > button:first-child {
                        background-color: #28a745;
                        color: white;
                        font-weight: bold;
                        border-radius: 8px;
                        height: 20px;
                        width: 160px;
                    }
                    div.stButton > button:hover {
                        background-color: #218838;
                        color: white;
                    }
                </style>
                """,
                unsafe_allow_html=True
            )

            if st.button("▶ Run", key="btn_run"):
                with st.spinner("🚀 Automating your scripts"):

                    # ---- Clear previous run's state so UI reflects the latest run ----
                    st.session_state.reports_ready = False
                    st.session_state.allure_zip_bytes = None
                    st.session_state.robot_zip_bytes = None
                    st.session_state.ts_label = None
                    st.session_state.allure_report_url = None
                    st.session_state.robot_report_url = None

                    # --- Resolve Python interpreter robustly (.venv -> venv -> current) ---
                    venv_candidates = []
                    venv_dir = project_root / ".venv"
                    if os.name == "nt":
                        venv_candidates += [
                            venv_dir / "Scripts" / "python.exe",
                            project_root / "venv" / "Scripts" / "python.exe"
                        ]
                    else:
                        venv_candidates += [
                            venv_dir / "bin" / "python",
                            project_root / "venv" / "bin" / "python"
                        ]
                    venv_candidates.append(Path(sys.executable))  # safe fallback

                    resolved_python = next(
                        (str(c) for c in venv_candidates if c and Path(c).is_file()),
                        None
                    )

                    # --- Ensure output dirs exist ---
                    robot_final_dir = project_root / "web_data" / "robot"
                    report_final_dir = project_root / "web_data" / "reports"
                    allure_results_dir = report_final_dir / "allure-results"
                    allure_report_dir = report_final_dir / "allure-report"

                    for d in (robot_final_dir, allure_results_dir, allure_report_dir):
                        d.mkdir(parents=True, exist_ok=True)

                    # --- Validate prerequisites & fail early with helpful messages ---
                    errors = []
                    if not project_root.is_dir():
                        errors.append(f"Invalid project_root: {project_root}")
                    if resolved_python is None:
                        errors.append(
                            "No Python interpreter found at .venv/venv, and sys.executable fallback is missing."
                        )
                    if not test_script_path.is_file():
                        errors.append(f"Uploaded test file not found at: {test_script_path}")

                    if errors:
                        st.error("❌ Cannot start test run:\n\n" + "\n".join(f"- {e}" for e in errors))
                        st.stop()

                    # --- Build pytest command ---
                    pytest_cmd = [
                        resolved_python, "-m", "pytest",
                        str(test_script_path),
                        "--robot-outputdir", str(robot_final_dir),
                        "--robot-output", "output.xml",
                        "--robot-log", "log.html",
                        "--robot-report", "report.html",
                        "--alluredir", str(allure_results_dir),
                        "-q",
                    ]

                    # --- Execute pytest ---
                    try:
                        result = subprocess.run(
                            pytest_cmd,
                            cwd=str(project_root),
                            capture_output=True,
                            text=True,
                            check=False,  # capture output even on non-zero exit
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"}
                        )
                        st.subheader("🧪 Pytest Output")
                        if result.stdout:
                            st.code(result.stdout, language="bash")
                        if result.returncode != 0:
                            st.warning(f"Pytest exited with code {result.returncode}")
                        if result.stderr:
                            st.code(result.stderr, language="bash")
                    except FileNotFoundError as fnf:
                        st.error(
                            "❌ Failed to start process (FileNotFoundError). "
                            "This usually means the Python interpreter path or CWD is invalid."
                        )
                        st.exception(fnf)
                        st.stop()
                    except Exception as e:
                        st.error("❌ Unexpected error while invoking pytest.")
                        st.exception(e)
                        st.stop()

                    # --- Generate Allure HTML report ---
                    st.success("📦 Generating Allure HTML report...")
                    try:
                        # Expecting you have a helper that returns the allure CLI path
                        allure_exe = resolve_allure_exe()
                        subprocess.run(
                            [allure_exe, "generate", str(allure_results_dir), "-o", str(allure_report_dir), "--clean"],
                            check=True,
                            cwd=str(project_root),
                            capture_output=True,
                            text=True
                        )
                    except NameError:
                        st.error("`resolve_allure_exe()` is not defined. Define it or hardcode the Allure CLI path.")
                    except FileNotFoundError:
                        st.error("Allure CLI not found. Install Allure and ensure it’s on PATH.")
                    except subprocess.CalledProcessError as e:
                        st.error("Allure report generation failed.")
                        st.code((e.stderr or e.stdout or ""), language="bash")

                    # --- Prepare links & bundles and store in session (PERSISTENCE) ---
                    final_robot_report = robot_final_dir / "report.html"
                    allure_index = allure_report_dir / "index.html"

                    # Served URLs (keep your current hardcoded ones if they work in your env)
                    allure_report_url = "http://localhost:63342/Webpage_single/web_data/reports/allure-report/index.html"
                    robot_report_url = "http://localhost:63342/Webpage_single/web_data/robot/report.html"

                    # Timestamp for file names
                    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

                    # Build in-memory ZIPs and store in session so they survive reruns
                    if allure_index.exists():
                        try:
                            # Zips the /reports folder which includes allure-report/ and allure-results/
                            st.session_state.allure_zip_bytes = zip_dir_to_bytes(
                                report_final_dir,
                                arc_prefix=f"allure_output_{ts}"
                            )
                        except Exception as e:
                            st.error("Failed to build Allure ZIP bundle.")
                            st.exception(e)
                            st.session_state.allure_zip_bytes = None

                        st.session_state.allure_report_url = allure_report_url

                    if final_robot_report.exists():
                        try:
                            st.session_state.robot_zip_bytes = zip_dir_to_bytes(
                                robot_final_dir,
                                arc_prefix=f"robot_output_{ts}"
                            )
                        except Exception as e:
                            st.error("Failed to build Robot ZIP bundle.")
                            st.exception(e)
                            st.session_state.robot_zip_bytes = None

                        st.session_state.robot_report_url = robot_report_url

                    # Mark ready if at least one bundle is available
                    st.session_state.ts_label = ts
                    st.session_state.reports_ready = bool(
                        (st.session_state.allure_zip_bytes is not None) or
                        (st.session_state.robot_zip_bytes is not None)
                    )

                    if st.session_state.reports_ready:
                        st.success("✅ Reports generated and bundles prepared.")
                    else:
                        st.warning("Reports not fully generated yet. Please check the previous steps/logs.")

                    # --- Show screenshots of failed tests (if any) ---
                    screenshot_dir = project_root / "web_data" / "screenshots"
                    if screenshot_dir.exists():
                        st.subheader("📸 Screenshots of Failed Tests")
                        for img_file in sorted(screenshot_dir.glob("*.png")):
                            st.image(str(img_file), caption=img_file.name)

        # --- PERSISTENT Links & Downloads (rendered on every rerun if ready) ---
        if st.session_state.reports_ready:
            st.subheader("📊 Allure Report")
            if st.session_state.allure_report_url:
                st.link_button(
                    "Open Allure report",
                    st.session_state.allure_report_url,
                    type="primary"
                )

            if st.session_state.allure_zip_bytes:
                st.download_button(
                    label="⬇ Download Allure bundle (report + results)",
                    data=st.session_state.allure_zip_bytes,
                    file_name=f"allure_bundle_{st.session_state.ts_label}.zip",
                    mime="application/zip",
                    key="btn_dl_allure",
                    help="Contains allure-report/ and allure-results/ folders"
                )
            else:
                st.info("Allure bundle is not available.")

            st.subheader("🤖 Robot Framework Reports")
            if st.session_state.get("robot_report_url"):
                st.link_button(
                    "Open Robot report",
                    st.session_state.robot_report_url,
                    type="primary"
                )

            if st.session_state.robot_zip_bytes:
                st.download_button(
                    label="⬇ Download Robot bundle (report, log, output)",
                    data=st.session_state.robot_zip_bytes,
                    file_name=f"robot_bundle_{st.session_state.ts_label}.zip",
                    mime="application/zip",
                    key="btn_dl_robot",
                    help="Contains the full Robot output directory (report.html, log.html, output.xml, etc.)"
                )
            else:
                st.info("Robot bundle is not available.")

            # Optional: light-weight control to clear state without page reload
            with st.expander("Advanced"):
                if st.button("Clear report state", key="btn_clear_state"):
                    for k in ("reports_ready", "allure_zip_bytes", "robot_zip_bytes",
                              "ts_label", "allure_report_url", "robot_report_url"):
                        st.session_state[k] = None if "bytes" in k or "url" in k else False
                    st.rerun()

if __name__ == '__main__':
    webpage_ui()