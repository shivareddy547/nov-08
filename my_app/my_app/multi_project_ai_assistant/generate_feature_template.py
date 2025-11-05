import os
import re
import yaml
import json
from pathlib import Path


# ------------------------------
# 1. Detect stack from package.json
# ------------------------------
def detect_stack(project_path):
    stack = {}
    pkg_path = Path(project_path) / "package.json"

    if not pkg_path.exists():
        print("❌ package.json not found in given path.")
        return stack

    with open(pkg_path, "r") as f:
        data = json.load(f)

    deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
    stack["react_version"] = deps.get("react", "unknown")

    if "vite" in deps:
        stack["bundler"] = "Vite"
    elif "next" in deps:
        stack["bundler"] = "Next.js"
    elif "react-scripts" in deps:
        stack["bundler"] = "CRA"
    else:
        stack["bundler"] = "Custom"

    if "redux" in deps or "redux-toolkit" in deps:
        stack["state_management"] = "Redux Toolkit"
    elif "zustand" in deps:
        stack["state_management"] = "Zustand"
    elif "mobx" in deps:
        stack["state_management"] = "MobX"
    else:
        stack["state_management"] = "None/Context API"

    if "bootstrap" in deps:
        stack["ui_library"] = "Bootstrap"
    elif "tailwindcss" in deps:
        stack["ui_library"] = "TailwindCSS"
    elif "mui" in deps or "@mui/material" in deps:
        stack["ui_library"] = "Material UI"
    else:
        stack["ui_library"] = "Custom CSS"

    if "axios" in deps:
        stack["api_library"] = "Axios"
    elif "react-query" in deps:
        stack["api_library"] = "React Query"
    else:
        stack["api_library"] = "Fetch API"

    return stack


# ------------------------------
# 2. Detect structure (components, pages, etc.)
# ------------------------------
def detect_structure(project_path):
    structure = {"components": [], "pages": [], "hooks": [], "context": []}

    for root, dirs, files in os.walk(project_path):
        if "node_modules" in root or "dist" in root:
            continue

        for f in files:
            if f.endswith((".js", ".jsx", ".ts", ".tsx")):
                rel = os.path.relpath(os.path.join(root, f), project_path)
                if "components" in rel:
                    structure["components"].append(rel)
                elif "pages" in rel:
                    structure["pages"].append(rel)
                elif "hooks" in rel:
                    structure["hooks"].append(rel)
                elif "context" in rel:
                    structure["context"].append(rel)

    for key in structure:
        structure[key] = structure[key][:5]  # sample first 5 entries

    return structure


# ------------------------------
# 3. Find representative component
# ------------------------------
def find_representative_component(project_path):
    component_file = None
    component_code = None
    min_lines = 9999

    for root, dirs, files in os.walk(project_path):
        if "node_modules" in root or "dist" in root:
            continue
        for f in files:
            if f.endswith((".js", ".jsx")) and "component" in root.lower():
                file_path = os.path.join(root, f)
                try:
                    with open(file_path, "r", encoding="utf-8") as file:
                        content = file.read()
                        if re.search(r"function\s+\w+\s*\(", content) or "const " in content and "=>" in content:
                            lines = len(content.splitlines())
                            if 5 < lines < min_lines:
                                min_lines = lines
                                component_file = file_path
                                component_code = content
                except Exception:
                    continue

    if component_file:
        print(f"📘 Found representative component: {component_file}")
    else:
        print("⚠️ No representative component found.")
    return component_file, component_code


# ------------------------------
# 4. Detect API endpoints (axios/fetch)
# ------------------------------
def detect_api_endpoints(project_path):
    api_calls = []
    pattern_axios = re.compile(r"axios\.(get|post|put|delete)\(['\"]([^'\"]+)['\"]")
    pattern_fetch = re.compile(r"fetch\(['\"]([^'\"]+)['\"]")

    for root, dirs, files in os.walk(project_path):
        if "node_modules" in root or "dist" in root:
            continue

        for f in files:
            if f.endswith((".js", ".jsx", ".ts", ".tsx")):
                file_path = os.path.join(root, f)
                try:
                    with open(file_path, "r", encoding="utf-8") as file:
                        content = file.read()

                        for match in pattern_axios.findall(content):
                            method, url = match
                            api_calls.append({
                                "method": method.upper(),
                                "endpoint": url,
                                "source_file": os.path.relpath(file_path, project_path)
                            })

                        for match in pattern_fetch.findall(content):
                            api_calls.append({
                                "method": "UNKNOWN (fetch)",
                                "endpoint": match,
                                "source_file": os.path.relpath(file_path, project_path)
                            })
                except Exception:
                    continue

    return api_calls[:10]  # limit to first 10 endpoints for readability


# ------------------------------
# 5. Generate final YAML template
# ------------------------------
def generate_template(stack, structure, example_file=None, example_code=None, api_endpoints=None):
    template = {
        "project_info": stack,
        "file_structure_example": structure,
        "example_component": {
            "file_path": os.path.relpath(example_file, start=os.getcwd()) if example_file else "N/A",
            "code_snippet": example_code.strip() if example_code else "No example found"
        },
        "detected_api_endpoints": api_endpoints or [],
        "feature_request_template": {
            "feature_name": "Add wishlist button to hotel card",
            "location_in_app": "src/components/HotelCard.js",
            "feature_description": "Add a toggle heart icon for adding/removing hotel from wishlist.",
            "ui_behavior": "When clicked, the heart toggles color and updates wishlist count.",
            "api_details": {
                "endpoint": "/api/wishlist/toggle",
                "method": "POST",
                "request_example": {"product_id": 123},
                "response_example": {"status": "added", "wishlist_count": 4}
            },
            "ui_library": stack.get("ui_library", "Custom"),
            "state_management": stack.get("state_management", "None"),
            "preferred_code_style": {
                "component_type": "functional",
                "language": "JavaScript",
                "css_usage": "Bootstrap classes or module CSS",
            },
            "expected_output_format": "Provide YAML with file_name, path, and code snippet for each file."
        }
    }

    return template


# ------------------------------
# 6. Main script
# ------------------------------
def main(project_path):
    print(f"🔍 Scanning project at: {project_path}")
    stack = detect_stack(project_path)
    structure = detect_structure(project_path)
    example_file, example_code = find_representative_component(project_path)
    api_endpoints = detect_api_endpoints(project_path)

    print(f"🔗 Found {len(api_endpoints)} API endpoints")
    template = generate_template(stack, structure, example_file, example_code, api_endpoints)

    output_path = Path(project_path) / "feature_request_template.yaml"
    with open(output_path, "w", encoding="utf-8") as f:
        yaml.dump(template, f, sort_keys=False, allow_unicode=True)

    print(f"✅ Template created at: {output_path}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        print("Usage: python generate_feature_template.py <project_path>")
    else:
        main(sys.argv[1])
