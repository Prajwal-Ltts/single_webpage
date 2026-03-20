import io
import re,os,time
import csv,json
import subprocess
import zipfile
from io import StringIO
from pathlib import Path

import pandas as pd
from collections import OrderedDict, defaultdict
# from selenium.webdriver.chrome.options import Options
from selenium.webdriver.firefox.options import Options
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.service import Service
#from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.firefox import GeckoDriverManager
from bs4 import BeautifulSoup
from PIL import Image
from io import BytesIO
from docx import Document

from azure_model import azure_image_pipeline


# from azure_modle import *
# List of relevant HTML tags to extract

relevant_tags = [
    'input', 'button', 'a', 'select', 'option', 'optgroup', 'textarea',
    'fieldset', 'legend', 'datalist', 'details', 'summary', 'dialog',
    'progress', 'meter', 'canvas', 'svg', 'map', 'area', 'picture', 'source',
    'track', 'b', 'i', 'strong', 'em', 'code', 'pre', 'kbd', 'samp', 'mark',
    'cite', 'abbr', 'time', 'aside', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'label',
    'table', 'tr', 'td', 'th', 'ul', 'ol', 'li', 'div', 'span',
    'iframe', 'script', 'link', 'meta', 'nav', 'header', 'footer',
    'section', 'article'
]


# Function to Extract and Filter Web Elements
def extract_elements(url):
    # driver_path = ChromeDriverManager().install()
    driver_path = GeckoDriverManager().install()
    service = Service(driver_path)
    # driver = webdriver.Chrome(service=service)
    driver = webdriver.Firefox(service=service)

    driver.get(url)
    time.sleep(10)
    WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.TAG_NAME, "body")))

    # Extract HTML content
    page_source = driver.page_source
    driver.quit()

    soup = BeautifulSoup(page_source, 'html.parser')

    elements = {}

    for tag in relevant_tags:
        found_tags = soup.find_all(tag)

        if not found_tags:  # Remove tags with zero occurrences
            continue

        filtered_elements = []
        for el in found_tags:
            attributes = {
                'name': el.get('name'),
                'id': el.get('id'),
                'class': el.get('class'),
                'placeholder': el.get('placeholder'),
                'type': el.get('type'),
                'text': el.text.strip(),
            }

            # Count null or empty attributes
            null_count = sum(1 for k, v in attributes.items() if v is None or v == "" or (isinstance(v, list) and not v))

            # Remove elements with 4 or more empty/null attributes
            if null_count < 4:
                filtered_elements.append(attributes)

        if filtered_elements:  # Ensure there are valid elements before adding to JSON
            elements[tag] = filtered_elements

    # Save extracted elements to JSON
    with open('./Data/elements.json', 'w') as f:
        json.dump(elements, f, indent=4)

    return elements

def extract_data_type_from_prompt(prompt_text, data_type):
    """
    Extracts content from a mark down code block of a specific data_type.

    Args:
        prompt_text (str): The input string with a markdown code block.
        data_type (str): The language identifier (e.g., 'csv', 'python').
    """
    # Use regex to extract only the Python code (from '```python' to '```')
    match = re.search(fr"```{data_type}(.*?)```", prompt_text, re.DOTALL)

    if match:
        clean_script = match.group(1).strip()  # Extracted Python code
    else:
        clean_script = None  # Fallback if no markdown format detected

    return clean_script


def extract_plain_csv(text: str) -> str:
    """Return only the CSV payload, stripping code fences and extra text."""
    if text is None:
        return ""
    # If it's inside triple backticks, prefer that block
    m = re.search(r"```(?:csv)?\s*(.*?)```", text, flags=re.S | re.I)
    if m:
        text = m.group(1)
    # Normalize newlines and trim
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    # Extra hardening: remove lingering code tags/backticks if any
    text = re.sub(r"^\s*(```+|<code>)\s*|\s*(```+|)\s*$", "", text)
    return text.strip()


def robust_read_csv(csv_text: str) -> pd.DataFrame:
    """Try reading CSV with autodetected separator; fallback to common ones."""
    if not csv_text.strip():
        raise ValueError("Empty CSV text.")
    # Try auto sep detection
    try:
        return pd.read_csv(StringIO(csv_text), sep=None, engine="python", encoding="utf-8-sig")
    except Exception:
        # Fallback to common separators
        for sep in [",", ";", "\t", "|"]:
            try:
                return pd.read_csv(StringIO(csv_text), sep=sep, engine="python", encoding="utf-8-sig")
            except Exception:
                continue
        # If still failing, re-raise the last exception in a friendly way
        return pd.read_csv(StringIO(csv_text), sep=",", engine="python", encoding="utf-8-sig")  # let it throw

def extract_locators_to_csv(input_path, output_path):
    """
    Parses a .ini-like file containing lines like:
        LoginPage.UsernameField = (By.XPATH, "//input[@name='username']")
    and writes a deduplicated, grouped CSV.

    - Uses a regex with a backreference so locator values containing quotes aren't truncated.
    """

    # Regex:
    #   1) PageName.ElementName
    #   2) By.<TYPE>   (e.g., By.XPATH, By.CSS_SELECTOR, By.ID)
    #   3) (' or ") ... same ' or " again  <-- backreference ensures proper closing
    pattern = re.compile(
        r"""^\s*                  # optional leading spaces
            ([A-Za-z_]\w*)        # page name (starts with letter/_ then word chars)
            \.
            ([A-Za-z_][\w-]*)     # element name (allow hyphens just in case)
            \s*=\s*
            \(By\.(\w+),\s*       # By.<TYPE>,
            (['"])(.*?)\4         # ('|") then value then the SAME quote again
            \)\s*$                # closing paren and optional spaces till end
        """,
        re.VERBOSE,
    )

    unique_locators = OrderedDict()
    unmatched_lines = []

    # Read and parse the input file
    # (utf-8-sig tolerates a BOM if present)
    with open(input_path, "r", encoding="utf-8-sig") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.rstrip("\n")
            m = pattern.match(line)
            if m:
                page, element, locator_type, _q, locator_value = m.groups()
                key = f"{page}.{element}"
                unique_locators[key] = [page, element, locator_type, locator_value]
            else:
                # Ignore blank or comment lines; record others for visibility.
                if line.strip() and not line.strip().startswith(("#", ";")):
                    unmatched_lines.append((lineno, line))

    # Group by PageName preserving insertion order
    grouped = defaultdict(list)
    for page, element, locator_type, locator_value in unique_locators.values():
        grouped[page].append([element, locator_type, locator_value])

    # Ensure output folder exists
    os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)

    # Write CSV
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(["PageName", "ElementName", "LocatorType", "LocatorValue"])
        for page in grouped.keys():  # preserves original order across pages
            for i, (element, locator_type, locator_value) in enumerate(grouped[page]):
                writer.writerow([page if i == 0 else "", element, locator_type, locator_value])

    print(f"✅ Deduplicated grouped CSV saved to {output_path}")

    if unmatched_lines:
        print("⚠️  Some lines did not match expected format (showing first 10):")
        for ln, txt in unmatched_lines[:10]:
            print(f"  Line {ln}: {txt}")
        if len(unmatched_lines) > 10:
            print(f"  ...and {len(unmatched_lines) - 10} more")


def json_to_csv(json_path, csv_output_path):
    """
    Convert structured form element web_data from a JSON file to a CSV file.

    Parameters:
    - json_path: str - path to the input JSON file
    - csv_output_path: str - desired path to save the output CSV
    """
    # Define headers
    headers = ['element_name', 'name', 'id', 'class', 'placeholder', 'type', 'text']
    rows = []

    # Load and process JSON
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    for element_type, elements in data.items():
        for elem in elements:
            row = {
                'element_name': element_type,
                'name': elem.get('name'),
                'id': elem.get('id'),
                'class': ' '.join(elem.get('class', [])),
                'placeholder': elem.get('placeholder'),
                'type': elem.get('type'),
                'text': elem.get('text')
            }
            rows.append(row)

    # Write to CSV
    with open(csv_output_path, 'w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)

    print(f"CSV file '{csv_output_path}' created successfully.")

def create_structure_from_string(path_list):
    # Convert the string to a list of paths
    # path_list = path_string.strip("[]").split(", ")
    # Get the root directory from the first path

    # Create folders and files
    for path in path_list:
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        with open(path, 'w') as f:
            pass  # Create empty file

    # Print the absolute path to the root directory
    root_dir = os.path.abspath("selenium_pytest_framework_created")
    print(f"Framework root directory created at: {root_dir}")
    return root_dir

def clean_summary(text):
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'[^a-zA-Z0-9.,!?\'"()\- ]', '', text)
    return text.strip()

def analyze_webpage_with_ocr_and_html(url):
    # Path to Tesseract executable

    # Set up Chrome WebDriver in headless mode
    options = Options()
    # options.add_argument("--headless")
    # driver = webdriver.Chrome(options=options)
    driver = webdriver.Firefox(options=options)
    try:
        driver.get(url)
        time.sleep(5)
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight + 500);")
        time.sleep(5)
        driver.execute_script("""
            const adClasses = ['widget widget_text','ad', 'adsbygoogle', 'sponsored', 'advertisement',
                               'Advertisement', 'Advertisement-Section' , 'col-12 mt-4 col-md-3'];
            adClasses.forEach(cls => {
                document.querySelectorAll(`.${cls}`).forEach(el => el.style.display = 'none');
            });
        """)

        time.sleep(3)

        # Set zoom level to 50% (like pressing Ctrl+Minus twice)
        driver.execute_script("document.body.style.zoom='0.5'")

        total_height = driver.execute_script("return document.body.scrollHeight")
        viewport_height = driver.execute_script("return window.innerHeight")
        num_screens = total_height // viewport_height + 1

        stitched_image = None
        for i in range(num_screens):
            driver.execute_script(f"window.scrollTo(0, {i * viewport_height});")
            time.sleep(1.5)
            png = driver.get_screenshot_as_png()
            img = Image.open(BytesIO(png))

            if stitched_image is None:
                stitched_image = Image.new("RGB", (img.width, total_height))

            stitched_image.paste(img, (0, i * viewport_height))

        # Save screenshot
        save_path = r"./Data/web_screenshot.png"  # Adjust path if needed
        stitched_image.save(save_path)
        print(f"Screenshot saved at: {save_path}")
        cleaned_summary = azure_image_pipeline(save_path,"Analyze this UI page and provide OCR info")

    finally:
        driver.quit()
    return cleaned_summary
#
# Function to extract sections from DOCX
def extract_sections_from_docx(docx_path):
    doc = Document(docx_path)
    sections = {
            "Description": [],
            # "Acceptance Criteria": [],
            # "Test Environment": []
    }

    current_section = None
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        if "Description" in text:
            current_section = "Description"
            continue
        # elif "Acceptance Criteria" in text:
        #     current_section = "Acceptance Criteria"
        #     continue
        # elif "Test Environment" in text:
        #     current_section = "Test Environment"
        #     continue
        if current_section:
            sections[current_section].append(text)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                cell_text = cell.text.strip()
                if "Description" in cell_text:
                    current_section = "Description"
                    continue
                # elif "Acceptance Criteria" in cell_text:
                #     current_section = "Acceptance Criteria"
                #     continue
                if current_section:
                    sections[current_section].append(cell_text)
    return sections

def resolve_allure_exe():
    """Find allure CLI executable; raise a clear error if not found."""
    candidates = ["allure"]
    if os.name == "nt":
        candidates.append("allure.bat")
    for c in candidates:
        try:
            subprocess.run([c, "--version"], capture_output=True, check=True)
            return c
        except Exception:
            pass
    # Try ALLURE_HOME env var
    ah = os.getenv("ALLURE_HOME")
    if ah:
        exe = os.path.join(ah, "bin", "allure.bat" if os.name == "nt" else "allure")
        if os.path.exists(exe):
            return exe
    raise RuntimeError("Allure CLI not found. Ensure it's installed and on PATH (winget/scoop/brew), "
                       "or set ALLURE_HOME to the installation directory.")


def extract_code(response_text, language):
    # Match code inside triple backticks with language
    pattern = rf"```{language}\n(.*?)```"
    match = re.search(pattern, response_text, re.DOTALL)
    return match.group(1).strip() if match else response_text



def json_to_csv_toon(json_path, csv_output_path):
    """
    Convert your 'toon' locator JSON to CSV.
    - Supports structure: { "<site>": { "u": <url>, "e": [ <element dict> ... ] }, ... }
    - Unpacks short keys and the 'l' list of [key,value] pairs.
    """
    headers = ['site', 'element_index', 'tag', 'name', 'id', 'class', 'placeholder', 'type', 'text', 'role']
    rows = []

    def attrs_list_to_dict(lval):
        """Turn l = [['id','foo'], ['text','bar'], ...] into {'id':'foo','text':'bar',...}"""
        attrs = {}
        if isinstance(lval, list):
            for item in lval:
                if isinstance(item, list) and len(item) >= 2:
                    key, val = str(item[0]), item[1]
                    # If the same key shows multiple times (rare), keep all
                    if key in attrs:
                        if isinstance(attrs[key], list):
                            attrs[key].append(val)
                        else:
                            attrs[key] = [attrs[key], val]
                    else:
                        attrs[key] = val
        return attrs

    # Load JSON (tolerate stray characters before the first '{')
    with open(json_path, 'r', encoding='utf-8') as f:
        raw = f.read()
    brace = raw.find('{')
    if brace > 0:
        raw = raw[brace:]
    data = json.loads(raw)

    if isinstance(data, dict):
        for site, payload in data.items():
            # Locate the list of elements
            if isinstance(payload, dict) and isinstance(payload.get('e'), list):
                elements = payload['e']
            elif isinstance(payload, list):  # fallback if a site maps directly to a list
                elements = payload
            else:
                continue

            for idx, elem in enumerate(elements):
                if not isinstance(elem, dict):
                    continue

                # Short keys present directly
                tag = elem.get('t')
                name = elem.get('n')
                el_id = elem.get('i')
                text = elem.get('x')
                role = elem.get('r')
                el_type = elem.get('type')  # rarely present directly
                placeholder = None
                classes = None

                # Attributes stored in 'l' as [key,value] pairs
                attrs = attrs_list_to_dict(elem.get('l'))

                # Prefer explicit short keys, backfill from attrs
                if name is None:
                    name = attrs.get('name')
                if el_id is None:
                    el_id = attrs.get('id')
                if text is None:
                    text = attrs.get('text')
                if role is None:
                    role = attrs.get('role')
                if el_type is None:
                    el_type = attrs.get('type')
                placeholder = attrs.get('placeholder')

                # Class may appear once or multiple times
                cval = attrs.get('class')
                if isinstance(cval, list):
                    classes = ' '.join(str(x) for x in cval)
                elif cval is not None:
                    classes = str(cval)

                rows.append({
                    'site': site,
                    'element_index': idx,
                    'tag': tag,
                    'name': name,
                    'id': el_id,
                    'class': classes,
                    'placeholder': placeholder,
                    'type': el_type,
                    'text': text,
                    'role': role,
                })

    # Write CSV
    with open(csv_output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)

    print(f"CSV file '{csv_output_path}' created with {len(rows)} rows.")

def zip_dir_to_bytes(dir_path, arc_prefix=None) -> bytes:
    """
    Zip an entire directory into memory (BytesIO) and return bytes.
    arc_prefix: Optional top-level folder name inside the ZIP.
    """
    dir_path = Path(dir_path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in dir_path.rglob("*"):
            if p.is_file():
                rel = p.relative_to(dir_path)
                arcname = Path(arc_prefix) / rel if arc_prefix else rel
                # Ensure POSIX-style paths in ZIP
                zf.write(p, arcname=str(arcname).replace("\\", "/"))
    buf.seek(0)
    return buf.read()


def zip_dirs_to_bytes(dirs, arc_prefix=None) -> bytes:
    """
    Zip multiple directories into memory. Each directory will be placed under arc_prefix/<dir_name>/...
    If arc_prefix is provided, ZIP will contain: arc_prefix/dir1/*, arc_prefix/dir2/* ...
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for d in dirs:
            d = Path(d)
            base_name = d.name  # folder appears as this in the archive
            for p in d.rglob("*"):
                if p.is_file():
                    rel = p.relative_to(d)
                    parts = [part for part in [arc_prefix, base_name, str(rel)] if part]
                    arcname = "/".join(parts).replace("\\", "/")
                    zf.write(p, arcname=arcname)
    buf.seek(0)
    return buf.read()