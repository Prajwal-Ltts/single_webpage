# DEFAULT reference path (unchanged)
DEFAULT_REF_MATRIX_PATH = r"Reference_Testmatrix_Format.csv"

def matrix_prompt(reference_csv_text: str | None = None):
    """
    Build prompt using either:
    - uploaded sample matrix CSV text (if provided), or
    - the default reference test matrix in the repo.
    """
    if reference_csv_text is None:
        # Fallback to default reference file in project
        with open(DEFAULT_REF_MATRIX_PATH, "r", encoding="utf-8") as f:
            reference_csv_text = f.read()

    gen_matrix_prompt = f"""
    Reference CSV format:
    {reference_csv_text}

    Based on Requirements, Generate or Design Testing Scenarios (include all possible Edge/Boundary scenario, border cases, positive and negative cases by following reference CSV Text Format only.
    Make sure Description should be brief & Summary coulmn data(eg:Task-SubTask) should be clear & relevant and Test Steps should more detailed(eg: Login-> perform operations -> Logout)

    STRICT RULES: 
    1. **Step#** = the step index ("1", "2", "3", ...).
    2. **Test Steps** = the single action text for that step (no inline numbering).

    NOTE:
    1.Make sure,we are generating this matrix as a checklist for code generation.
    2.Return CSV text ONLY (no markdown fences, no commentary). Use UTF-8, CRLF line endings, double-quote every field, and escape inner quotes by doubling them.
    """
    return gen_matrix_prompt

img_prompt = """
**Role**: Analyze this UI Screenshot from a software QA tester's perspective.
Your goal is to extract all relevant information needed to design comprehensive test scenarios. 
1. Give info in key points, with few words in each key.Provide concise acurate summary of each key element
2. **UI Elements**: For each page, list all interactive components (buttons, dropdowns, links, text fields, icons).
3. **Functional Actions**: Describe what each element does (e.g., Log In button → navigates to Homepage).
4. **Validation Rules**: Include constraints (e.g., email format, file upload size/type).
NOTE: Provide (20-30 lines) mainly required info, further it can useful for designing detailed test steps.
"""

img_data_prompt = """
Go through this UI_Details  
Your goal is to concise summary of each key element and Provide the required information needed to design comprehensive test cases. 
NOTE: Provide (15-20 lines) mainly required info, further it can useful for designing detailed test steps.
"""