import os
import re
import sys
import time
import json
import webview
from openai import AzureOpenAI


# =========================
# Azure OpenAI Client
# =========================
def _get_azure_client():
    client = AzureOpenAI(
    api_key=os.getenv("AZURE_OPENAI_API_KEY"),
    api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
    )
    return client


def azure_pipeline(prompt: str, temp: float = 0.7) -> str:
    """
    Sends a prompt to Azure OpenAI Chat Completions and returns the content string.
    """
    try:
        client = _get_azure_client()
        deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")

        response = client.chat.completions.create(
            model=deployment,  # model = "deployment_name"
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a senior UI automation engineer with 10+ years of experience in testing web applications."
                        " You specialize in identifying edge cases, writing detailed test matrices, "
                        "and ensuring complete coverage of UI components."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=temp,
        )
        return response.choices[0].message.content
    except Exception as e:
        if "maximum context length" in str(e).lower() or "tokens" in str(e).lower():
            return "❌ Prompt too long: exceeds token limit. Please shorten your input."
        return f"⚠️ Unexpected error occurred: {e}"


# =========================
# Naming Helper (for INI flow)
# =========================
def suggest_element_name(html: str) -> str:
    """
    Asks the LLM to suggest a semantic element name from the HTML.
    """
    prompt = f"""
            You are a UI automation expert. Based on the following HTML snippet, suggest a short, semantic name for the element.
            Avoid generic names like 'button1' or 'input2'. Use meaningful names like 'SubmitButton', 'UsernameField', etc.
            Respond with only the name, no explanation.

            HTML:
            {html}
            """
    name = azure_pipeline(prompt)
    # Sanitize and truncate
    return re.sub(r"\W+", "_", (name or "").strip())[:40] or "Element"


# =========================
# Compact locator logic (TOON-style) for JSON
# =========================
def generate_locators(el: dict):
    """
    Produce at most 3 locator strategies, in the order of stability.
    'el' is a dict with keys: tag, id, name, text, role, disabled, dataTestId
    """
    locators = []

    if el.get("id"):
        locators.append(["id", el["id"]])

    if el.get("dataTestId"):
        locators.append(["css", f'[data-testid="{el["dataTestId"]}"]'])

    if el.get("name"):
        locators.append(["name", el["name"]])

    text = el.get("text")
    if text:
        locators.append(["text", text])

    if el.get("role"):
        locators.append(["role", el["role"]])

    # Always fallback
    locators.append(["tag", el.get("tag", "*")])

    return locators[:3]


def convert_to_toon(url: str, elements: list) -> dict:
    """
    Convert a list of element feature dicts into the TOON structure:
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
    toon = {"u": url, "e": []}

    for el in elements:
        toon_el = {
            "t": (el.get("tag") or "*"),
            "s": 0 if el.get("disabled") else 1,
            "l": generate_locators(el),
        }
        if el.get("id"):
            toon_el["i"] = el["id"]
        if el.get("name"):
            toon_el["n"] = el["name"]
        if el.get("text"):
            toon_el["x"] = el["text"]
        if el.get("role"):
            toon_el["r"] = el["role"]

        toon["e"].append(toon_el)

    return toon


def make_elem_dedupe_key(el: dict) -> str:
    """
    Build a lightweight de-duplication key for merging pages.
    """
    parts = [
        el.get("tag") or "",
        el.get("id") or "",
        el.get("name") or "",
        el.get("dataTestId") or "",
        el.get("role") or "",
        (el.get("text") or "")[:80]
    ]
    return "||".join(parts)


# =========================
# Main WebView Launcher
# =========================
def launch_capture_browser(url: str):
    class JSBridge:
        """
        Bridge receives:
          - set_context(name)
          - capture(payload)                   -> right-click OR bulk item
          - bulk_start({url, path?})           -> start a bulk session (capture current page URL)
          - bulk_end()                         -> convert+merge and write to locators.json
        """

        def __init__(self):
            self.page_context = ""
            # (Optional) Very light rate limiter for file IO bursts (INI only)
            self._last_write_ts = 0.0
            self._min_gap_ms = 10  # ~100 writes/sec max

            # Bulk accumulation (for JSON)
            self._bulk_active = False
            self._bulk_items_raw = []  # store raw feature dicts
            self._bulk_json_path = "./web_data/all_locators.json"
            self._bulk_url = ""

        # -------------------
        # Context
        # -------------------
        def set_context(self, name):
            if name:
                self.page_context = name.strip()
                print(f"Page context set to: {self.page_context}")

        # -------------------
        # Bulk controls
        # -------------------
        def bulk_start(self, payload=None):
            """
            Initialize bulk session and set page URL (and optional JSON path).
            payload: { url?: str, path?: str }
            """
            self._bulk_active = True
            self._bulk_items_raw = []
            self._bulk_url = ""
            if isinstance(payload, dict):
                self._bulk_url = (payload.get("url") or "").strip()
                if payload.get("path"):
                    self._bulk_json_path = payload["path"]
            os.makedirs(os.path.dirname(self._bulk_json_path), exist_ok=True)
            print(f"⬇️ Bulk session started. URL: {self._bulk_url or '(unknown)'}  Output: {self._bulk_json_path}")

        def bulk_end(self):
            """
            Convert raw items -> TOON; merge into existing locators.json under self.page_context.
            Deduplicate elements by a stable key.
            """
            try:
                # 1) Convert to TOON for this page
                toon_obj = convert_to_toon(self._bulk_url, self._bulk_items_raw)

                # 2) Read existing file (dict keyed by page context)
                if os.path.exists(self._bulk_json_path):
                    with open(self._bulk_json_path, "r", encoding="utf-8") as f:
                        root = json.load(f)
                    if not isinstance(root, dict):
                        root = {}
                else:
                    root = {}

                # 3) Merge under page_context
                ctx = self.page_context or "Page"
                existing = root.get(ctx)

                if not existing:
                    # First time for this context
                    root[ctx] = toon_obj
                else:
                    # Merge: keep the latest URL, merge/dedupe 'e'
                    existing["u"] = toon_obj["u"] or existing.get("u") or ""
                    old_e = existing.get("e") or []
                    new_e = toon_obj.get("e") or []

                    # Rebuild raw-ish elements to produce comparable keys
                    def _to_raw(el_compact: dict) -> dict:
                        # Recover raw fields from compact where possible
                        return {
                            "tag": el_compact.get("t"),
                            "id": el_compact.get("i"),
                            "name": el_compact.get("n"),
                            "text": el_compact.get("x"),
                            "role": el_compact.get("r"),
                            # dataTestId is not stored in compact; infer from locators if present
                            "dataTestId": _extract_datatestid(el_compact.get("l") or []),
                            "disabled": 0 if el_compact.get("s", 1) else 1,
                        }

                    def _extract_datatestid(locs):
                        for kind, val in locs:
                            if kind == "css" and isinstance(val, str) and "data-testid" in val:
                                # css like [data-testid="..."]
                                m = re.search(r'\[data-testid="([^"]+)"\]', val)
                                if m:
                                    return m.group(1)
                        return None

                    # Build sets for de-dup
                    seen = set()
                    merged_raw = []

                    # Seed with existing ones
                    for elc in old_e:
                        raw = _to_raw(elc)
                        k = make_elem_dedupe_key(raw)
                        if k not in seen:
                            seen.add(k)
                            merged_raw.append(raw)

                    # Add new ones
                    for raw in self._bulk_items_raw:
                        k = make_elem_dedupe_key(raw)
                        if k not in seen:
                            seen.add(k)
                            merged_raw.append(raw)

                    # Re-convert merged_raw -> compact TOON
                    root[ctx] = convert_to_toon(existing["u"], merged_raw)

                # 4) Write back to disk
                with open(self._bulk_json_path, "w", encoding="utf-8") as f:
                    json.dump(root, f, ensure_ascii=False, indent=2)

                print(f"✅ Bulk merged {len(self._bulk_items_raw)} elements into "
                      f"{self._bulk_json_path} under '{self.page_context}'")

            except Exception as e:
                print(f"❌ Failed writing {self._bulk_json_path}: {e}")
            finally:
                self._bulk_active = False
                self._bulk_items_raw = []
                self._bulk_url = ""

        # -------------------
        # Core capture
        # -------------------
        def capture(self, payload):
            """
            Receives element data from JS and either:
             - bulk mode (mode='bulk'): accumulate raw fields to convert later -> JSON (TOON)
             - default (right-click): LLM -> tuple -> append to INI
            """
            if not self.page_context:
                print("No context set. Skipping capture.")
                return

            html = (payload or {}).get("html")
            mode = (payload or {}).get("mode")  # 'bulk' for Fetch All; None for right-click
            if not html:
                print("Invalid element capture request (no HTML).")
                return

            if mode == "bulk":
                # Expect raw fields from JS
                tag = (payload.get("tag") or "").lower()
                el = {
                    "tag": tag,
                    "id": payload.get("id") or None,
                    "name": payload.get("name") or None,
                    "text": (payload.get("text") or "").strip()[:200],
                    "role": payload.get("role") or None,
                    "disabled": bool(payload.get("disabled", False)),
                    "dataTestId": payload.get("dataTestId") or None,
                }
                self._bulk_items_raw.append(el)
                return

            # ---- Right-click flow (INI) ----
            try:
                # 1) Generate a variable name
                name = suggest_element_name(html)
                var_name = f"{self.page_context}.{name}"

                # 2) Compose the LLM prompt (kept as before)
                web_element_prompt = """
                You are an experienced Selenium Automation Engineer. Your task is to analyze the following raw HTML
                snippet and generate the most robust and maintainable locator strategy (XPath or CSS or ID or other locator)
                for Selenium WebDriver.
                Choose the best option based on stability, readability, and resistance to UI layout changes.
                Output a Python-style page object variable in this format:
                Note : Just Only provide xpath/css/web-element not explanation or other info.
                which can be stored in the variable for future use of webelements for automation
                And response should be like first locator name and locator.
                example : (By.ID, 'locator_id'), (By.XPATH, 'locator_xpath'),(By.CSS_SELECTOR, 'locator_cssname').. etc
                
                Now process the following HTML snippets
                """
                response = azure_pipeline(
                    prompt=f"{web_element_prompt}{var_name}:{html}" + "Finally give only one suitable and best xpath."
                )
                # 3) Extract the first (...) tuple-like content from response
                start = (response or "").find("(")
                end = (response or "").rfind(")")
                if start != -1 and end != -1 and end > start:
                    locator_tuple_str = response[start: end + 1]
                    snippet = f"{var_name} = {locator_tuple_str}\n"

                    # Optional tiny throttle for smoother disk writes during bulk RC
                    now = time.time() * 1000.0
                    if now - self._last_write_ts < self._min_gap_ms:
                        time.sleep((self._min_gap_ms - (now - self._last_write_ts)) / 1000.0)
                    self._last_write_ts = time.time() * 1000.0

                    self._append_ini(snippet)
                    print(f"📝 Wrote to INI: {var_name}")
                else:
                    print("No valid parentheses found in model response. Skipping INI write.")
            except Exception as e:
                print(f"Error processing element: {e}")

        # -------------------
        # File writes (INI)
        # -------------------
        def _append_ini(self, snippet: str):
            ini_path = os.path.join("web_data", "fetched_locators.ini")
            os.makedirs(os.path.dirname(ini_path), exist_ok=True)
            with open(ini_path, "a", encoding="utf-8") as f:
                f.write(snippet)

    # =========================
    # Injected JavaScript
    # =========================
    # Adds:
    #  - Refresh button (top-right)
    #  - Fetch All (top-left): bulk_start({url}) -> many capture(mode='bulk', fields) -> bulk_end()
    #  - Right-click: single capture (INI)
    js_code = """(async function () {
  let pageName = window.prompt("Enter a name for the Page Context (e.g., ToolsQA, LoginPage):");
  if (pageName) {
    await window.pywebview.api.set_context(pageName);
  } else {
    alert("Page context not provided. Right-clicks and Fetch All will be ignored.");
    return;
  }

  // ------------------------------
  // UI Buttons
  // ------------------------------

  // Refresh (top-right)
  const refreshBtn = document.createElement('button');
  refreshBtn.innerText = '⟳';
  refreshBtn.title = 'Refresh Page';
  refreshBtn.style.position = 'fixed';
  refreshBtn.style.top = '8px';
  refreshBtn.style.right = '8px';
  refreshBtn.style.padding = '6px 10px';
  refreshBtn.style.zIndex = '2147483647';
  refreshBtn.style.backgroundColor = '#fff';
  refreshBtn.style.border = '1px solid #999';
  refreshBtn.style.borderRadius = '5px';
  refreshBtn.style.cursor = 'pointer';
  refreshBtn.onclick = () => location.reload();
  document.body.appendChild(refreshBtn);

  // Fetch All (top-left)
  const fetchAllBtn = document.createElement('button');
  fetchAllBtn.innerText = 'Fetch All';
  fetchAllBtn.title = 'Scan page and capture locators for visible/interactive elements (TOON JSON)';
  fetchAllBtn.style.position = 'fixed';
  fetchAllBtn.style.top = '8px';
  fetchAllBtn.style.left = '8px';
  fetchAllBtn.style.padding = '6px 10px';
  fetchAllBtn.style.zIndex = '2147483647';
  fetchAllBtn.style.backgroundColor = '#fff';
  fetchAllBtn.style.border = '1px solid #999';
  fetchAllBtn.style.borderRadius = '5px';
  fetchAllBtn.style.cursor = 'pointer';
  document.body.appendChild(fetchAllBtn);

  // ------------------------------
  // Utilities
  // ------------------------------
  function isVisible(el) {
    const style = window.getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    const notHidden = style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0';
    const hasBox = (rect.width > 0 && rect.height > 0);
    return notHidden && hasBox;
  }
  function isInteractive(el) {
    const tags = ['BUTTON', 'A', 'INPUT', 'SELECT', 'TEXTAREA'];
    return tags.includes(el.tagName) ||
           el.hasAttribute('onclick') ||
           el.getAttribute('role') === 'button' ||
           el.getAttribute('data-testid') ||
           el.getAttribute('aria-label');
  }
  function safeText(el) {
    return (el.innerText || '').trim().slice(0, 200);
  }

  // Right-click: single capture -> INI
  window.addEventListener('contextmenu', async function (e) {
    e.preventDefault();
    const target = e.target;

    const html = target.outerHTML;
    const text = safeText(target);
    const id = target.id || null;
    const name = target.getAttribute('name') || null;
    const role = target.getAttribute('role') || null;
    const dataTestId = target.getAttribute('data-testid') || null;
    const disabled = !!(target.disabled);

    const tag = (target.tagName || '').toLowerCase();

    await window.pywebview.api.capture({ html, text, id, name, role, dataTestId, disabled, tag });
  });

  // Fetch All: bulk -> JSON (TOON)
  fetchAllBtn.addEventListener('click', async () => {
    try {
      fetchAllBtn.disabled = true;
      fetchAllBtn.innerText = 'Fetching...';

      // (1) Signal start of bulk session (capture current URL)
      await window.pywebview.api.bulk_start({ url: location.href /*, path: 'ui_sandbox/webpage_objects/data/locators.json' */ });

      // Gather candidates
      const all = Array.from(document.querySelectorAll('*'))
        .filter(el => (isVisible(el) || isInteractive(el)));

      // Basic de-duplication to reduce noise
      const seen = new Set();
      const filtered = [];
      for (const el of all) {
        const key = [
          el.tagName,
          el.id || '',
          el.getAttribute('name') || '',
          el.getAttribute('data-testid') || '',
          el.getAttribute('aria-label') || '',
          safeText(el)
        ].join('::');
        if (!seen.has(key)) {
          seen.add(key);
          filtered.push(el);
        }
      }

      const BATCH = 25;
      const DELAY_MS = 250;

      for (let i = 0; i < filtered.length; i++) {
        const target = filtered[i];

        const payload = {
          mode: 'bulk',
          html: target.outerHTML,
          text: safeText(target),
          id: target.id || null,
          name: target.getAttribute('name') || null,
          role: target.getAttribute('role') || null,
          dataTestId: target.getAttribute('data-testid') || null,
          disabled: !!(target.disabled),
          tag: (target.tagName || '').toLowerCase()
        };

        // Fire-and-forget; throttle every BATCH items
        window.pywebview.api.capture(payload);

        if (i % BATCH === 0) {
          await new Promise(r => setTimeout(r, DELAY_MS));
        }
      }

      // (3) End bulk session -> Python will convert & merge to JSON
      await window.pywebview.api.bulk_end();

      fetchAllBtn.innerText = 'Done ✓';
      setTimeout(() => {
        fetchAllBtn.innerText = 'Fetch All';
        fetchAllBtn.disabled = false;
      }, 1200);
    } catch (err) {
      console.error('Bulk capture failed:', err);
      try { await window.pywebview.api.bulk_end(); } catch(e){}
      fetchAllBtn.innerText = 'Fetch All';
      fetchAllBtn.disabled = false;
      alert('Bulk capture failed. Check console for details.');
    }
  });
})();"""

    def inject_js():
        try:
            print("Injecting JS...")
            webview.windows[0].evaluate_js(js_code)
        except Exception as e:
            print(f"JS injection failed: {e}")

    window = webview.create_window(
        "Auto Locator – Capture",
        url.strip(),
        js_api=JSBridge(),
        width=1024,
        height=768,
        confirm_close=True
    )
    window.events.loaded += inject_js

    # Use Edge (WebView2) backend on Windows if available; will fallback otherwise
    webview.start(debug=False, gui="edgechromium")


# =========================
# Entry point
# =========================
def main():

    url = sys.argv[1] if len(sys.argv) > 1 else "about:blank"
    # url = "https://www.toolsqa.com/selenium-training/"
    launch_capture_browser(url)


if __name__ == "__main__":
    main()
