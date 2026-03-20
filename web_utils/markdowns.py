api_background_css = """
    .stApp {
      background: linear-gradient(135deg,
            #dee3ea 0%,     /* Mist Gray Blue */
            #a7b3c2 50%,    /* Medium Blue Gray */
            #6f8296 100%    /* Navy Mist */
      );
      background-attachment: fixed;
      background-size: cover;
      background-repeat: no-repeat;
    }
    section.main > div {
      background-color: rgba(255, 255, 255, 0.9);
      border-radius: 12px;
      padding: 14px;
      box-shadow: 0 6px 18px rgba(0, 0, 0, 0.10);
    }
    """



# --- Button CSS (only affects primary buttons i.e., the Run button) ---
run_button_css = """
    <style>
    /* Style only primary buttons (we'll set only the Run button to primary) */
    .stButton > button[kind="primary"] {
      background-color: #22c55e; /* Green */
      color: white;
      border: 1px solid #16a34a;
      border-radius: 8px;
      padding: 0.45rem 1rem;
      font-weight: 600;
      box-shadow: 0 2px 0 rgba(0,0,0,0.06);
    }

    /* Hover */
    .stButton > button[kind="primary"]:hover {
      background-color: #16a34a;
      border-color: #15803d;
    }

    /* Active/Pressed */
    .stButton > button[kind="primary"]:active {
      background-color: #15803d;
      border-color: #14532d;
    }

    /* Focus ring for accessibility */
    .stButton > button[kind="primary"]:focus {
      outline: 2px solid #34d39933;
    }

    /* Disabled state */
    .stButton > button[kind="primary"][disabled] {
      background-color: #86efac;
      border-color: #6ee7b7;
      color: white;
      opacity: 0.85;
    }

    /* Optional: Dark mode adjustment */
    @media (prefers-color-scheme: dark) {
      .stButton > button[kind="primary"] {
        color: #f8fafc;
      }
    }
    </style>
    """



"""
genai_markdown.py
----------------
Central registry for supported test categories (Web, Desktop, API), languages,
test runners (frameworks), automation engines/tools, file extensions, and MIME
resolvers for saving/downloading generated scripts.

Usage example in Streamlit:

    from api_markdown import (
        all_supported_categories,
        all_supported_languages,
        get_test_runners,
        get_automation_engines,
        resolve_extension_and_mime,
        validate_combo,
    )

    category = st.selectbox("Category", all_supported_categories())
    language = st.selectbox("Language", all_supported_languages(category))
    test_runner = st.selectbox("Test Framework (Runner)", get_test_runners(category, language))
    # For API, you may show client libs instead of "engines"; see get_automation_engines() docstring
    engine = None
    if category in ("web", "desktop"):
        engine = st.selectbox("Automation Tool", get_automation_engines(category, language))

    # Validate combo (optional)
    ok, msg = validate_combo(category, language, test_runner, engine)
    if not ok:
        st.error(msg)
        st.stop()

    # Compute file extension + MIME + "effective_kind" (feed to your extractor)
    ext, mime, effective_kind = resolve_extension_and_mime(
        language=language,
        test_runner=test_runner,
        engine=engine,
        category=category
    )

    # Generate your script text as `write_script` and save/download with `ext` and `mime`.
"""

# =========================
# 0) Optional UI Constants
# =========================

API_PROTOCOLS = [
    "--Select Protocols--",
    "REST API",
    "SOAP",
    "GraphQL",
    "gRPC",
    "WebSockets",
]

# =================================================
# 1) Category → Language → Test Runners (Frameworks)
# =================================================
# NOTE: These are "test runners" i.e., the frameworks that manage tests,
# assertions, fixtures, reporting. They are NOT the browser/desktop engines.

WEB_TEST_RUNNERS = {
    "python": ["pytest", "unittest", "robot", "behave"],
    "javascript / typescript": ["jest", "mocha", "cucumber"],  # cucumber-js
    "java": ["testng", "junit"],
    "c#": ["nunit", "xunit", "mstest"],
    "ruby": ["rspec", "cucumber"],
    "kotlin": ["testng", "junit"],
}

DESKTOP_TEST_RUNNERS = {
    "python": ["pytest", "unittest", "robot", "behave"],
    "c#": ["nunit", "xunit", "mstest"],
    "java": ["testng", "junit"],
    # Robot as a "language" is also supported in DESKTOP_AUTOMATION_ENGINES below
    "robot framework": ["robot"],  # keyword-driven; often no separate "runner" dropdown
}

API_TEST_RUNNERS = {
    "python": ["pytest", "unittest", "robot", "behave"],
    "java": ["restassured", "testng", "junit"],  # RestAssured acts as client+assert lib
    "javascript / typescript": ["jest", "mocha", "supertest", "newman"],
    "c#": ["nunit", "xunit", "restsharp"],
    "ruby": ["rspec"],
    "go": ["go testing", "resty"],
    "postman": ["newman"],
    "kotlin": ["ktor test"],
}

# =======================================================
# 2) Category → Language → Automation Engines / Libraries
# =======================================================
# NOTE: These are the tools that actually automate browsers/desktop or send HTTP.
# For API, "engines" below is interpreted as "client libs" (not strictly separate).

WEB_AUTOMATION_ENGINES = {
    "python": ["playwright", "selenium"],
    "javascript / typescript": ["playwright", "cypress", "webdriverio", "selenium"],
    "java": ["selenium", "playwright"],
    "c#": ["selenium", "playwright"],
    "ruby": ["capybara"],  # Capybara typically controls Selenium or other drivers
    "kotlin": ["selenium", "playwright"],
}

DESKTOP_AUTOMATION_ENGINES = {
    "python": ["pywinauto", "winappdriver", "sikulix", "pyautogui"],
    "c#": ["flaui", "winappdriver", "white"],
    "java": ["winappdriver", "sikulix"],
    "robot framework": ["rpa.windows", "sikuli", "autoit"],
}

API_CLIENT_LIBS = {
    "python": ["requests", "httpx"],
    "java": ["restassured", "okhttp"],
    "javascript / typescript": ["supertest", "axios", "node-fetch"],
    "c#": ["restsharp", "httpclient"],
    "ruby": ["faraday", "httparty"],
    "go": ["resty", "net/http"],
    "kotlin": ["ktor client"],
    "postman": ["newman"],  # runner for Postman collections
}

# =======================================
# 3) Language Defaults: File Extensions
# =======================================

EXTENSIONS = {
    "python": ".py",
    "java": ".java",
    "javascript / typescript": ".js",  # default to JS if the combined label is used
    "javascript": ".js",
    "typescript": ".ts",
    "c#": ".cs",
    "ruby": ".rb",
    "go": ".go",
    "kotlin": ".kt",
    "postman": ".json",
    "robot framework": ".robot",  # if the "language" itself is robot
}

# =================================================
# 4) Framework-Specific Overrides (Runners/Libraries)
# =================================================
# These override the extension when a runner is chosen (highest priority).
# E.g., 'robot' => .robot, 'behave'/'cucumber' => .feature

FRAMEWORK_EXTENSIONS = {
    # Runners (general)
    "pytest": ".py",
    "unittest": ".py",
    "robot": ".robot",
    "behave": ".feature",   # Gherkin primary artifact
    "cucumber": ".feature", # JS/Ruby BDD

    # Java/C#/JS runners & libs
    "testng": ".java",
    "junit": ".java",
    "nunit": ".cs",
    "xunit": ".cs",
    "mstest": ".cs",
    "jest": ".js",
    "mocha": ".js",

    # API-specific frameworks/clients
    "restassured": ".java",
    "restsharp": ".cs",
    "supertest": ".js",
    "newman": ".json",
    "go testing": ".go",
    "resty": ".go",
    "ktor test": ".kt",
}

# ===========================================================
# 5) MIME Types (for correct Streamlit download content-type)
# ===========================================================

MIME_BY_EXTENSION = {
    ".py": "text/x-python",
    ".java": "text/x-java-source",
    ".js": "application/javascript",
    ".ts": "application/typescript",
    ".cs": "text/plain",
    ".rb": "text/x-ruby",
    ".go": "text/x-go",
    ".json": "application/json",
    ".kt": "text/plain",
    ".robot": "text/x-robotframework",
    ".feature": "text/x-gherkin",
    ".txt": "text/plain",
}

# =======================================
# 6) Normalizers & Public Helper Functions
# =======================================

def _norm(s: str) -> str:
    return (s or "").strip().lower()

def _normalize_language(lang: str) -> str:
    l = _norm(lang)
    # common aliases
    if l in ("javascript/typescript", "js/ts", "javascript & typescript"):
        return "javascript / typescript"
    if l in ("js",):
        return "javascript"
    if l in ("ts",):
        return "typescript"
    return l

def _normalize_runner(framework: str) -> str:
    return _norm(framework)

def _normalize_engine(engine: str) -> str:
    return _norm(engine)

def all_supported_categories():
    return ["web", "desktop", "api"]

def all_supported_languages(category: str):
    c = _norm(category)
    if c == "web":
        return list(WEB_TEST_RUNNERS.keys())
    if c == "desktop":
        return list(DESKTOP_TEST_RUNNERS.keys())
    if c == "api":
        return list(API_TEST_RUNNERS.keys())
    return []

def get_test_runners(category: str, language: str):
    """
    Returns the list of supported TEST RUNNERS/FRAMEWORKS for a given category+language.
    """
    c = _norm(category)
    l = _normalize_language(language)
    if c == "web":
        return WEB_TEST_RUNNERS.get(l, [])
    if c == "desktop":
        return DESKTOP_TEST_RUNNERS.get(l, [])
    if c == "api":
        return API_TEST_RUNNERS.get(l, [])
    return []

def get_automation_engines(category: str, language: str):
    """
    For WEB/DESKTOP: returns automation engines (Selenium, Playwright, WinAppDriver, etc.)
    For API: returns HTTP client libraries / runners (e.g., requests, RestAssured, Newman).
    """
    c = _norm(category)
    l = _normalize_language(language)
    if c == "web":
        return WEB_AUTOMATION_ENGINES.get(l, [])
    if c == "desktop":
        return DESKTOP_AUTOMATION_ENGINES.get(l, [])
    if c == "api":
        return API_CLIENT_LIBS.get(l, [])
    return []

def validate_combo(category: str, language: str, test_runner: str, engine: str | None = None):
    """
    Validate if (category, language, test_runner[, engine]) is a supported combination.
    For API, 'engine' is optional (client libs are separate from runner).
    Returns (bool_ok, message_if_not_ok)
    """
    c = _norm(category)
    l = _normalize_language(language)
    r = _normalize_runner(test_runner)
    e = _normalize_engine(engine) if engine else None

    if l not in all_supported_languages(c):
        return False, f"Unsupported language '{language}' for category '{category}'."

    runners = get_test_runners(c, l)
    if r not in [ _normalize_runner(x) for x in runners ]:
        return False, f"Unsupported test runner '{test_runner}' for {category} / {language}."

    if c in ("web", "desktop"):
        engines = get_automation_engines(c, l)
        if e is None:
            return False, f"Please select an automation tool for {category}."
        if e not in [ _normalize_engine(x) for x in engines ]:
            return False, f"Unsupported automation tool '{engine}' for {category} / {language}."
    return True, ""

def resolve_extension_and_mime(language: str, test_runner: str | None, engine: str | None = None, category: str | None = None):
    """
    Decide the file extension and MIME for a generated script, plus an 'effective_kind'
    you can pass to your code extractor (e.g., 'robot', 'feature', 'python', 'java', 'csharp', etc.).

    Priority:
      1) FRAMEWORK_EXTENSIONS override (e.g., 'robot' => '.robot', 'behave'/'cucumber' => '.feature')
      2) Language default EXTENSIONS (e.g., python => .py, java => .java)
      3) Fallback '.txt'

    Notes:
      - 'javascript / typescript' defaults to '.js'. If you expose a TS toggle, pass 'typescript' explicitly.
      - Robot language or Robot runner both resolve to '.robot'.
      - Behave/Cucumber resolve to '.feature'. (If you want steps .py too, handle that separately in your app.)
      - API tools like 'newman' => '.json', 'restassured' => '.java', 'restsharp' => '.cs'.
    """
    lang_raw = _normalize_language(language)
    runner_raw = _normalize_runner(test_runner) if test_runner else ""
    engine_raw = _normalize_engine(engine) if engine else ""
    cat_raw = _norm(category) if category else ""

    # 1) Framework-first override
    ext = FRAMEWORK_EXTENSIONS.get(runner_raw)

    # 2) Specialize some multi-language engines, if desired (optional).
    #    This does NOT change priority but can refine the language inference for ext selection.
    #    Engines: selenium/playwright/winappdriver/sikulix/flaui/pywinauto/etc.
    multi_lang_engines = {"selenium", "playwright", "winappdriver", "sikulix", "flaui", "pywinauto", "cypress", "webdriverio", "capybara"}
    if not ext and engine_raw in multi_lang_engines:
        # No runner override; pick based on language
        ext = EXTENSIONS.get(lang_raw)

    # 3) Language fallback
    if not ext:
        ext = EXTENSIONS.get(lang_raw, ".txt")

    # Effective kind for your extractor
    if runner_raw == "robot" or lang_raw == "robot framework":
        effective_kind = "robot"
    elif runner_raw in ("behave", "cucumber"):
        effective_kind = "feature"
    else:
        if lang_raw == "c#":
            effective_kind = "csharp"
        elif lang_raw == "javascript / typescript":
            effective_kind = "javascript"
        else:
            effective_kind = lang_raw if lang_raw in (
                "python", "java", "javascript", "typescript",
                "ruby", "go", "kotlin", "postman"
            ) else "text"

    mime = MIME_BY_EXTENSION.get(ext, "text/plain")
    return ext, mime, effective_kind