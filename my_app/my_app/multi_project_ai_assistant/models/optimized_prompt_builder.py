# /media/shivareddy/E/oct-2025/15_evg/oct/my_app/multi_project_ai_assistant/models/optimized_prompt_builder.py

import json
from typing import List, Dict, Any

class OptimizedPromptBuilder:
    def __init__(self):
        pass

    def build_optimized_system_prompt(self, user_query: str, project_context: str, requirements_data: Dict) -> str:
        """Build optimized system prompt with paths only - NO FILE CONTENT"""

        requirements = requirements_data.get("requirements", [])
        feature_request = requirements_data.get("feature_request", "")
        feature_details = requirements_data.get("feature_details", {})

        prompt_parts = []

        # === 1. ROLE DEFINITION ===
        prompt_parts.append("You are a multi-project AI assistant that generates file changes based on requirements.")
        prompt_parts.append("")

        # === 2. PROJECT CONTEXT - PATHS ONLY ===
        prompt_parts.append("AVAILABLE PROJECT STRUCTURE (PATHS ONLY - NO FILE CONTENT):")
        prompt_parts.append(project_context)  # This should be the paths-only context
        prompt_parts.append("")

        # === 3. FEATURE REQUEST ===
        prompt_parts.append(f"FEATURE REQUEST: {feature_request}")
        if feature_details.get('description'):
            prompt_parts.append(f"DESCRIPTION: {feature_details.get('description')}")
        prompt_parts.append("")

        # === 4. SPECIFIC REQUIREMENTS - PATHS ONLY ===
        if requirements:
            prompt_parts.append("SPECIFIC FILE CHANGES REQUIRED:")
            for i, req in enumerate(requirements, 1):
                component = req.get('component', '')
                requirement = req.get('requirement', '')
                component_type = req.get('componentType', 'component')

                # Determine file path
                if component_type.lower() == 'page':
                    file_path = f"src/pages/{component}.jsx"
                elif component_type.lower() == 'layout':
                    file_path = f"src/layouts/{component}.jsx"
                else:
                    file_path = f"src/components/{component}.jsx"

                prompt_parts.append(f"{i}. {file_path}")
                prompt_parts.append(f"   - {requirement}")
            prompt_parts.append("")

        # === 5. OUTPUT INSTRUCTIONS ===
        prompt_parts.append("""
OUTPUT REQUIREMENTS:
- Respond ONLY with valid YAML
- Start with 'projects:'
- Include complete file content for each modified/created file
- Use proper YAML indentation (2 spaces)
- No explanations outside YAML
- Generate working, complete code

YAML FORMAT:
projects:
  - project_path: "/project/path"
    project_type: "react"
    files:
      - path: "src/components/File.jsx"
        content: |
          import React from 'react';
          // Complete file content

install_commands:
  - "npm install package-name"

packages:
  rails_gems: []
  react_dependencies: []
  react_devDependencies: []
""")

        return "\n".join(prompt_parts)

    def extract_requirements_from_query(self, user_query: str) -> Dict:
        """Extract requirements from user query"""
        try:
            if isinstance(user_query, str):
                return json.loads(user_query)
            elif isinstance(user_query, dict):
                return user_query
            else:
                return {}
        except:
            return {}