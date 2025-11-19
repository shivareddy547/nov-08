
import ollama
import json
import re
import requests
import os
from typing import List, Dict, Optional
import tiktoken
from config import Config
class OllamaQueryHandler:
    def __init__(self, model_name: str = "qwen3-coder:480b-cloud", db=None):
        self.model_name = model_name
        self.db = db  # Store database reference
        self.available_models = self.get_available_models()

        if model_name not in self.available_models:
            print(f"⚠️  Model '{model_name}' not found in available models.")
            if self.available_models:
                available_model_list = list(self.available_models.keys())
                similar_models = [m for m in available_model_list if any(part in m for part in model_name.split(':'))]
                if similar_models:
                    self.model_name = similar_models[0]
                    print(f"🔧 Using similar model '{self.model_name}' instead.")
                else:
                    self.model_name = available_model_list[0]
                    print(f"🔧 Using available model '{self.model_name}' instead.")
            else:
                print("❌ No Ollama models found.")
                self.model_name = None
        else:
            print(f"✅ Model '{model_name}' found and selected.")

    def get_available_models(self) -> Dict:
        """Get list of available Ollama models"""
        try:
            models_response = ollama.list()
            models = {}

            if isinstance(models_response, dict):
                if 'models' in models_response:
                    for model in models_response['models']:
                        model_name = model.get('name')
                        if model_name:
                            models[model_name] = model
                else:
                    for key, value in models_response.items():
                        if isinstance(value, dict) and 'name' in value:
                            models[value['name']] = value
            elif isinstance(models_response, list):
                for model in models_response:
                    if isinstance(model, dict) and 'name' in model:
                        models[model['name']] = model

            if not models:
                models = {
                    "qwen3-coder:480b-cloud": {"name": "qwen3-coder:480b-cloud"},
                    "deepseek-coder:6.7b-instruct": {"name": "deepseek-coder:6.7b-instruct"},
                    "codellama:latest": {"name": "codellama:latest"},
                }

            return models

        except Exception as e:
            print(f"❌ Error getting models from Ollama: {e}")
            return {
                "qwen3-coder:480b-cloud": {"name": "qwen3-coder:480b-cloud"},
                "deepseek-coder:6.7b-instruct": {"name": "deepseek-coder:6.7b-instruct"},
                "codellama:latest": {"name": "codellama:latest"},
            }

    def _call_api_provider(self, prompt: str, provider: str, model_name: str = None, api_key: str = None) -> str:
        """
        Common method to call appropriate API provider

        Args:
            prompt: The prompt to send to the API
            provider: The provider name ("ollama", "anthropic", "openai", "openrouter")
            model_name: Model name to use
            api_key: API key for the provider

        Returns:
            str: The API response content

        Raises:
            Exception: If provider is unknown or API call fails
        """
        if provider == "ollama":
            return self._call_ollama_api(prompt, model_name)
        elif provider == "anthropic":
            return self._call_anthropic_api(prompt, model_name, api_key)
        elif provider == "openai":
            return self._call_openai_api(prompt, model_name, api_key)
        elif provider == "openrouter":
            return self._call_openrouter_api(prompt, model_name, api_key)
        else:
            raise ValueError(f"❌ Unknown provider: {provider}")


    def is_new_feature_request(requirement: dict) -> bool:
        """
        Check if any component in the requirements has isNewComponent=True.
        """
        requirements = requirement.get("requirements", [])
        for req in requirements:
            if req.get("isNewComponent", False):
                return True
        return False
    def modify_component_based_on_requirement(self, requirement_data: dict, redis_manager, user_id: int = None,
                                            project_id: str = "default", provider: str = "ollama",
                                            model_name: str = None, api_key: str = None) -> str:
        """Modify components based on the requirement JSON format and return YAML output with multi-provider support"""
        try:
            print(f"🎯 Processing requirement data with provider: {provider}, model: {model_name}")

            # Extract the actual requirement data from the nested structure
            actual_requirement_data = self._extract_actual_requirements(requirement_data)
            if not actual_requirement_data:
                return "❌ Error: Could not extract valid requirement data"

            feature_request = actual_requirement_data.get('feature_request', '')
            requirements = actual_requirement_data.get('requirements', [])
            reference_components = actual_requirement_data.get('referenceComponents', {})
            reference_paths = actual_requirement_data.get('referencePaths', [])
            feature_details = actual_requirement_data.get('feature_details', {})
            is_new_component = self.is_new_feature_request(requirements)

            print(f"🎯 Actual feature request: {feature_request}")
            print(f"📋 Actual requirements to process: {len(requirements)}")

            # Debug: print all actual requirements
            for i, req in enumerate(requirements):
                print(f"  {i+1}. Component: '{req.get('component')}', New: {req.get('isNewComponent', False)}, Requirement: '{req.get('requirement', '')[:50]}...'")

            # Get the project structure
            project_structure = redis_manager.get_project_structure(project_id, user_id)
            project_roots = []

            if project_structure and 'projects' in project_structure:
                for project_key, project_data in project_structure['projects'].items():
                    project_root = project_data.get('project_root')
                    if project_root:
                        project_roots.append(project_root)
                        print(f"📁 Found project root: {project_root}")

            if not project_roots:
                print("⚠️  No project roots found, will use default in YAML output")

            print("====reference_pathsreference_pathsreference_paths")
            print(reference_paths)
            # Get reference components
            all_reference_components = redis_manager.get_reference_components(reference_paths, user_id, project_id)

            # Also include manually provided reference components
            for comp_name, comp_data in reference_components.items():
                if 'appCode' in comp_data:
                    all_reference_components[comp_name] = comp_data['appCode']

            modified_files = []
            packages_to_install = set()

            # Process each requirement using the appropriate provider
            for req in requirements:
                component_name = req.get('component')
                requirement_text = req.get('requirement', '')
                is_new_component = is_new_component
                component_type = req.get('componentType', 'component')
                file_path = req.get('filePath')

                print(f"🔧 Processing component '{component_name}': '{requirement_text}' (New: {is_new_component})")

                # Find ALL component files using the IMPROVED logic
                component_files = self._find_component_files_improved(
                    component_name, redis_manager, user_id, project_id
                )

                if component_files and not is_new_component:
                    print(f"✅ Found {len(component_files)} existing component files for: {component_name}")

                    # Debug: print found files
                    for comp_file in component_files:
                        print(f"   - {comp_file.get('file_path')}")

                    # Use the first file as the main file to modify, but include all in prompt
                    main_component_file = component_files[0]

                    # Modify existing component with ALL component files in prompt
                    result = self.modify_existing_component_with_provider(
                        main_component_file,
                        feature_details.get('description', requirement_text),
                        all_reference_components,
                        redis_manager,
                        user_id,
                        project_id,
                        provider,
                        model_name,
                        api_key,
                        component_files  # Pass all found files
                    )
                    if result:
                        modified_files.append(result)
                        print(f"✅ Modified existing component: {result['path']}")
                else:
                    # Create new component
                    if not file_path:
                        if component_type == 'page':
                            file_path = f"src/pages/{component_name}.jsx"
                        elif component_type == 'layout':
                            file_path = f"src/layouts/{component_name}.jsx"
                        else:
                            file_path = f"src/components/{component_name}.jsx"

                    result = self.create_new_component_with_provider(
                        component_name,
                        feature_details.get('description', requirement_text),
                        all_reference_components,
                        file_path,
                        provider,
                        model_name,
                        api_key,
                        redis_manager,
                        user_id,
                        project_id
                    )
                    if result:
                        modified_files.append(result)
                        print(f"✅ Created new component: {result['path']}")

            # Generate YAML output - pass redis_manager and user_id for database access
            return self.generate_yaml_output(modified_files, packages_to_install, project_roots, redis_manager, user_id)

        except Exception as e:
            print(f"❌ Error processing requirement: {str(e)}")
            import traceback
            traceback.print_exc()
            return f"❌ Error processing requirement: {str(e)}"

    def _find_component_files_improved(self, component_name: str, redis_manager, user_id: int, project_id: str) -> List[Dict]:
        """Improved component file search that filters out non-component files"""
        try:
            # First, get all files that might match the component name
            all_matching_files = redis_manager.find_component_file(component_name, user_id, project_id)

            if not all_matching_files:
                print(f"❌ No files found for component: {component_name}")
                return []

            print(f"🔍 Found {len(all_matching_files)} potential files for '{component_name}'")

            # Filter out non-component files
            valid_component_files = []

            for file_data in all_matching_files:
                file_path = file_data.get('file_path', '').lower()
                content = file_data.get('content', '')

                # Skip files that are clearly not React components
                if self._is_valid_component_file(file_path, content, component_name):
                    valid_component_files.append(file_data)
                    print(f"✅ Valid component file: {file_path}")
                else:
                    print(f"❌ Skipping non-component file: {file_path}")

            return valid_component_files

        except Exception as e:
            print(f"❌ Error in improved component search: {e}")
            return []

    def _is_valid_component_file(self, file_path: str, content: str, component_name: str) -> bool:
        """Check if a file is a valid React component file"""

        # Skip files in public/ directory (these are usually static assets)
        if file_path.startswith('public/') or '/public/' in file_path:
            print(f"   ⚠️  Skipping public directory file: {file_path}")
            return False

        # Skip obviously non-code files
        non_code_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.svg', '.ico', '.pdf', '.zip', '.tar', '.gz']
        if any(file_path.endswith(ext) for ext in non_code_extensions):
            return False

        # Check for valid code file extensions
        valid_extensions = ['.js', '.jsx', '.ts', '.tsx', '.css', '.scss', '.html', '.json']
        if not any(file_path.endswith(ext) for ext in valid_extensions):
            print(f"   ⚠️  Skipping file with invalid extension: {file_path}")
            return False

        # Check if content looks like a React component
        if content and content not in ["[Binary file - content not readable]", "[Error reading file:"]:
            content_lower = content.lower()

            # Look for React component patterns
            react_indicators = [
                'react', 'import react', 'from react',
                'function ' + component_name.lower(),
                'class ' + component_name.lower(),
                'const ' + component_name.lower(),
                'export default',
                'jsx', 'tsx'
            ]

            if any(indicator in content_lower for indicator in react_indicators):
                return True

            # For App component specifically, look for routing patterns
            if component_name.lower() == 'app':
                app_indicators = ['router', 'route', 'browserrouter', 'switch', 'routes']
                if any(indicator in content_lower for indicator in app_indicators):
                    return True

        return False

    # Update these methods to accept provider parameters
    def modify_existing_component_yaml(self, component_file: Dict, requirement: str,
                                      reference_components: Dict[str, str], redis_manager,
                                      user_id: int, project_id: str, provider: str = "ollama",
                                      model_name: str = None, api_key: str = None) -> Optional[Dict]:
        """Enhanced method that now accepts provider parameters"""
        return self.modify_existing_component_with_provider(
            component_file, requirement, reference_components, redis_manager,
            user_id, project_id, provider, model_name, api_key
        )

    def create_new_component_yaml(self, component_name: str, requirement: str,
                                 reference_components: Dict[str, str], custom_file_path: str = None,
                                 provider: str = "ollama", model_name: str = None,
                                 api_key: str = None, redis_manager=None, user_id: int = None,  # Add these
                                 project_id: str = None) -> Optional[Dict]:  # Add this
        """Enhanced method that now accepts provider parameters"""
        return self.create_new_component_with_provider(
            component_name, requirement, reference_components, custom_file_path,
            provider, model_name, api_key,
            redis_manager, user_id, project_id  # Pass these through
        )

    def build_prompt_with_references(
            self,
            file_path: str,
            requirement: str,
            current_content: str,
            reference_components: Dict[str, str],
            is_new_component: bool,
            component_name: str = None,
            component_files: List[Dict] = None,
            redis_manager=None,
            user_id: int = None,        # Already accepts user_id
            project_id: str = None      # Already accepts project_id
        ) -> str:
        # Method implementation can now use user_id and project_id if needed
        # For example, you could add context about the specific user/project:
        prompt_parts = []
        if user_id and project_id:
            prompt_parts.append(f"Working on project: {project_id} for user: {user_id}\n")

        # --- Header / Role Instruction ---
        if is_new_component:
            prompt_parts.append(
                "You are a senior React + TypeScript expert. "
                "Please create a new feature for my existing React typescript stack application based on the details below.\n"
            )
        else:
            prompt_parts.append(
                "You are a senior React + TypeScript expert. "
                "Please modify the existing feature in my React typescript stack application according to the requirements below.\n"
            )


        # --- Requirements Section ---
        prompt_parts.append("### Requirements:\n")
        prompt_parts.append(requirement.strip() + "\n")

        # --- Existing Code Section ---
        prompt_parts.append("### Existing Project Files:\n")

        if component_files:
            for i, comp_file in enumerate(component_files, 1):
                comp_file_path = comp_file.get("file_path", "unknown")
                comp_content = comp_file.get("content", "")

                # Skip binary/unreadable files
                if not comp_content or comp_content in ["[Binary file - content not readable]", "[Error reading file:]"]:
                    continue

                prompt_parts.append(f"--- File {i}: {comp_file_path} ---")
                prompt_parts.append(comp_content.strip())
                prompt_parts.append(f"--- End of {comp_file_path} ---\n")

        # --- Reference Components Section ---
        if reference_components:
            prompt_parts.append("### Reference Components (Use these as patterns):\n")
            for ref_name, ref_content in reference_components.items():
                if not ref_content or ref_content in ["[Binary file - content not readable]", "[Error reading file:]"]:
                    continue
                prompt_parts.append(f"--- Reference: {ref_name} ---")
                prompt_parts.append(ref_content.strip())
                prompt_parts.append(f"--- End of {ref_name} ---\n")

        # --- Output Rules ---
        prompt_parts.append("### Output Instructions:\n")
        user_id = 1
        project_id = "new-my-blue-app"

        project_base_path = f"{Config.BASE_PROJECT_DIR}/{user_id}/{project_id}"

        prompt_parts.append(
            "Return ONLY the complete feature implementation in **valid YAML** format.\n"
            "Do not include explanations, markdown, or comments.\n"
            "Your response must follow the exact schema below:\n\n"
            "Make sure there should not be any issues with code syntax errors\n"
            "```yaml\n"
            f"projects:\n"
            f"  - project_path: \"{project_base_path}\"\n"
            f"    project_type: \"react\"\n"
            f"    files:\n"
            f"      - path: \"<file_path>\"\n"
            f"        content: |\n"
            f"          <full_file_content>\n"
            f"    install_commands:\n"
            "```\n\n"
            "Ensure all code files are included under `files` with proper indentation and full content.\n"
            "Do not output markdown fences (```) or extra text.\n"
        )


        # --- Final Notes ---
        prompt_parts.append(
            "\nFocus on producing clean, production-quality React + TypeScript code that follows the reference patterns provided above."
        )

        return "\n".join(prompt_parts)


    def modify_existing_component_with_provider(self, component_file: Dict, requirement: str,
                                              reference_components: Dict[str, str], redis_manager,
                                              user_id: int, project_id: str, provider: str = "ollama",
                                              model_name: str = None, api_key: str = None,
                                              component_files: List[Dict] = None) -> Optional[Dict]:
        """Modify existing component using specified provider with multiple component files support"""
        file_path = component_file['file_path']
        current_content = component_file['content']

        if not current_content or current_content in ["[Binary file - content not readable]", "[Error reading file:"]:
            print(f"❌ Cannot read file content: {file_path}")
            return None

        # Prepare the modification prompt with reference components AND all component files
        prompt = self.build_prompt_with_references(
            file_path=file_path,
            requirement=requirement,
            current_content=current_content,
            reference_components=reference_components,
            is_new_component=False,
            component_name=os.path.basename(file_path).split('.')[0],
            component_files=component_files,
            redis_manager=redis_manager,
            user_id=user_id,        # Now passing user_id
            project_id=project_id   # Now passing project_id
        )

        print("======= modify_existing_component_with_provider =======")
        print(prompt[:1000] + "..." if len(prompt) > 1000 else prompt)  # Print first 1000 chars for debugging
        print("========================================================")

        try:
            print(f"🤖 Generating modification for existing component: {file_path} using {provider}...")


            # Use common provider method
            print(prompt)

            response=""
            #response = self._call_api_provider(prompt, provider, model_name, api_key)

            # Clean up the response to remove any explanatory text
            cleaned_content = self.clean_ai_response(response)

            # Return with the ORIGINAL file path, not a new one
            return cleaned_content

        except Exception as e:
            print(f"❌ Error generating modification with {provider}: {str(e)}")
            return None

    def create_new_component_with_provider(self, component_name: str, requirement: str,
                                         reference_components: Dict[str, str], custom_file_path: str = None,
                                         provider: str = "ollama", model_name: str = None,
                                         api_key: str = None, redis_manager=None, user_id: int = None,
                                         project_id: str = None) -> Optional[Dict]:
        """Create a new component using specified provider"""
        # Determine file path for new component
        if custom_file_path:
            file_path = custom_file_path
        else:
            file_path = f"src/components/{component_name}.jsx"

        # Also search for any existing related files to include in context
        related_files = []

        # Prepare the creation prompt with reference components
        prompt = self.build_prompt_with_references(
            file_path=file_path,
            requirement=requirement,
            current_content="",
            reference_components=reference_components,
            is_new_component=True,
            component_name=component_name,
            component_files=related_files,
            redis_manager=redis_manager,
            user_id=user_id,        # Now passing user_id
            project_id=project_id   # Now passing project_id
        )


        print("======= create_new_component_with_provider =======")
        print(prompt)
        print("===================================================")


        try:
            print(f"🤖 Creating new component: {component_name} using {provider}...")



            # Use common provider method
            print(prompt)

            response=""
            #response = self._call_api_provider(prompt, provider, model_name, api_key)

            print("=====rerererererrerererererererererrerererere=======")
            print(response)

            # Clean up the response
            cleaned_content = self.clean_ai_response(response)

            return cleaned_content

        except Exception as e:
            print(f"❌ Error creating component with {provider}: {str(e)}")
            return None

    # ... (keep all the existing API methods: _call_ollama_api, _call_anthropic_api, etc.)
    # ... (keep all the existing helper methods: _extract_actual_requirements, clean_ai_response, etc.)
    # ... (keep all the existing YAML generation methods: generate_yaml_output, etc.)

    def _call_ollama_api(self, prompt: str, model_name: str = None) -> str:
        """Call Ollama API"""
        model_to_use = model_name or self.model_name
        if not model_to_use:
            raise Exception("No model specified for Ollama")

        response = ollama.chat(
            model=model_to_use,
            messages=[{'role': 'user', 'content': prompt}]
        )
        return response['message']['content']

    def _call_anthropic_api(self, prompt: str, model_name: str, api_key: str) -> str:
        """Call Anthropic API"""
        if not api_key:
            api_key = os.getenv('ANTHROPIC_API_KEY')
        if not api_key:
            raise Exception("Anthropic API key not provided")
        if not model_name:
            model_name = "claude-3-sonnet-20240229"

        headers = {
            'x-api-key': api_key,
            'Content-Type': 'application/json',
            'anthropic-version': '2023-06-01'
        }

        payload = {
            'model': model_name,
            'messages': [
                {'role': 'user', 'content': prompt}
            ],
            'max_tokens': 8000,
            'temperature': 0.1
        }

        response = requests.post(
            'https://api.anthropic.com/v1/messages',
            headers=headers,
            json=payload,
            timeout=120
        )

        if response.status_code != 200:
            error_msg = f"Anthropic API error: {response.status_code}"
            try:
                error_data = response.json()
                error_msg += f" - {error_data.get('error', {}).get('message', 'Unknown error')}"
            except:
                error_msg += f" - {response.text}"
            raise Exception(error_msg)

        result = response.json()
        return result['content'][0]['text']

    def _call_openai_api(self, prompt: str, model_name: str, api_key: str) -> str:
        """Call OpenAI API"""
        if not api_key:
            api_key = os.getenv('OPENAI_API_KEY')
        if not api_key:
            raise Exception("OpenAI API key not provided")
        if not model_name:
            model_name = "gpt-4"

        headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json'
        }

        payload = {
            'model': model_name,
            'messages': [
                {'role': 'system', 'content': 'You are an expert full-stack developer specializing in React and Ruby on Rails. You generate precise code implementations.'},
                {'role': 'user', 'content': prompt}
            ],
            'temperature': 0.1,
            'max_tokens': 8000
        }

        response = requests.post(
            'https://api.openai.com/v1/chat/completions',
            headers=headers,
            json=payload,
            timeout=120
        )

        if response.status_code != 200:
            error_msg = f"OpenAI API error: {response.status_code}"
            try:
                error_data = response.json()
                error_msg += f" - {error_data.get('error', {}).get('message', 'Unknown error')}"
            except:
                error_msg += f" - {response.text}"
            raise Exception(error_msg)

        result = response.json()
        return result['choices'][0]['message']['content']

    def _call_openrouter_api(self, prompt: str, model_name: str, api_key: str) -> str:
        """Call OpenRouter API"""
        if not api_key:
            api_key = os.getenv('OPENROUTER_API_KEY')
        if not api_key:
            raise Exception("OpenRouter API key not provided")
        if not model_name:
            model_name = "anthropic/claude-3-sonnet"

        headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
            'HTTP-Referer': 'http://localhost:5000',
            'X-Title': 'Multi-Project AI Assistant'
        }

        payload = {
            'model': model_name,
            'messages': [
                {'role': 'system', 'content': 'You are an expert full-stack developer specializing in React and Ruby on Rails. You generate precise code implementations.'},
                {'role': 'user', 'content': prompt}
            ],
            'temperature': 0.1,
            'max_tokens': 8000
        }

        response = requests.post(
            'https://openrouter.ai/api/v1/chat/completions',
            headers=headers,
            json=payload,
            timeout=120
        )

        if response.status_code != 200:
            error_msg = f"OpenRouter API error: {response.status_code}"
            try:
                error_data = response.json()
                error_msg += f" - {error_data.get('error', {}).get('message', 'Unknown error')}"
            except:
                error_msg += f" - {response.text}"
            raise Exception(error_msg)

        result = response.json()
        return result['choices'][0]['message']['content']

    def _extract_actual_requirements(self, requirement_data: dict) -> Optional[dict]:
        """Extract the actual requirement data from the nested frontend structure"""
        try:
            print("🔍 Extracting actual requirements from nested structure...")

            # If this is already the actual requirement data, return it
            if 'requirements' in requirement_data:
                print("✅ Direct requirement data found")
                return requirement_data

            # Check if we have a 'message' field containing JSON string
            if 'message' in requirement_data:
                message_content = requirement_data['message']
                print(f"📥 Found 'message' field, type: {type(message_content)}")

                if isinstance(message_content, str):
                    # Clean the string - handle triple quotes and extra quotes
                    cleaned_message = message_content.strip()

                    # Remove triple quotes if present
                    if cleaned_message.startswith('"""') and cleaned_message.endswith('"""'):
                        cleaned_message = cleaned_message[3:-3].strip()
                    elif cleaned_message.startswith('"') and cleaned_message.endswith('"'):
                        cleaned_message = cleaned_message[1:-1].strip()

                    print(f"🔧 Cleaning message content: {cleaned_message[:100]}...")

                    try:
                        # Parse the JSON
                        parsed_data = json.loads(cleaned_message)
                        print("✅ Successfully parsed inner JSON from message field")
                        return parsed_data
                    except json.JSONDecodeError as e:
                        print(f"❌ Failed to parse inner JSON: {e}")
                        return None
                else:
                    # Message is already a dict
                    print("✅ Message field is already a dictionary")
                    return message_content

            print("❌ No valid requirement data structure found")
            return None

        except Exception as e:
            print(f"❌ Error extracting requirements: {e}")
            return None

    def clean_ai_response(self, response: str) -> str:
        """
        Cleans markdown code block fences (like ```yaml or ```)
        from an AI response to produce pure YAML for DB storage.
        """
        cleaned = response.strip()
        # Remove leading or trailing markdown fences
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned)
        return cleaned.strip()

    def clean_ai_response2(self, content: str) -> str:
        """Clean AI response to remove explanatory text and markdown"""
        lines = content.split('\n')
        code_lines = []
        in_code = False
        code_block_delimiter = None

        for line in lines:
            stripped_line = line.strip()

            # Handle code block delimiters
            if stripped_line.startswith('```'):
                if not in_code:
                    # Check for language specifier
                    if len(stripped_line) > 3:
                        code_block_delimiter = stripped_line
                    in_code = True
                else:
                    in_code = False
                    code_block_delimiter = None
                continue

            if in_code:
                code_lines.append(line)
            elif not any(keyword in line.lower() for keyword in [
                'here is', 'modified code', 'changes:', 'explanation',
                'i understand', 'based on', 'created component',
                'here\'s the', 'sure', 'certainly', 'i\'ll create'
            ]):
                # Only add non-code lines that don't contain explanatory text
                code_lines.append(line)

        cleaned_content = '\n'.join(code_lines).strip()

        # Remove any remaining markdown code block indicators that might have been missed
        cleaned_content = re.sub(r'^```[a-zA-Z]*\n', '', cleaned_content)
        cleaned_content = re.sub(r'\n```$', '', cleaned_content)

        return cleaned_content

    def generate_yaml_output(self, modified_files: List[Dict], packages_to_install: set, project_roots: List[str] = None, redis_manager=None, user_id: int = None) -> str:
        """Generate YAML output in the required format with dynamic project paths"""
        print("===== Generating YAML Output =====")
        print(f"Project roots: {project_roots}")

        yaml_output = []

        # Get projects with types from database
        projects_with_types = self._get_projects_with_types_from_db(user_id, redis_manager, project_roots)

        if not projects_with_types:
            # Fallback to original logic if no database info
            print("⚠️  No projects found from database, using fallback")
            if not project_roots:
                project_roots = ["/media/shivareddy/E/oct-2025/15_evg/oct/my-blue-app"]
                print(f"⚠️  Using default project path: {project_roots[0]}")

            projects_with_types = []
            for project_root in project_roots:
                projects_with_types.append({
                    'path': project_root,
                    'type': self._detect_project_type_from_path(project_root)
                })

        # Projects section with dynamic paths
        yaml_output.append("projects:")

        for i, project in enumerate(projects_with_types):
            project_path = project['path']
            project_type = project['type']

            yaml_output.append(f"  - project_path: \"{project_path}\"")
            yaml_output.append(f"    project_type: \"{project_type}\"")

            # Only add files to the first project for simplicity, or distribute as needed
            if i == 0 and modified_files:
                yaml_output.append("    files:")
                for file_data in modified_files:
                    yaml_output.append(f"      - path: \"{file_data['path']}\"")
                    yaml_output.append("        content: |")
                    for line in file_data['content'].split('\n'):
                        yaml_output.append(f"          {line}")
            else:
                yaml_output.append("    files: []")

        # Install commands section with dynamic paths
        yaml_output.append("")
        yaml_output.append("install_commands:")

        for project in projects_with_types:
            project_path = project['path']
            project_type = project['type']

            if project_type == 'react':
                if packages_to_install:
                    packages_list = " ".join(packages_to_install)
                    yaml_output.append(f"  - \"cd {project_path} && npm install {packages_list}\"")
                else:
                    yaml_output.append(f"  - \"cd {project_path} && npm install\"")
            elif project_type == 'rails':
                if packages_to_install:
                    # For Rails, you might want to handle gems differently
                    packages_list = " ".join(packages_to_install)
                    yaml_output.append(f"  - \"cd {project_path} && bundle add {packages_list}\"")
                else:
                    yaml_output.append(f"  - \"cd {project_path} && bundle install\"")

        # Packages section
        yaml_output.append("")
        yaml_output.append("packages:")
        yaml_output.append("  rails_gems: []")
        yaml_output.append("  react_dependencies:")
        if packages_to_install:
            for package in packages_to_install:
                yaml_output.append(f"    - \"{package}\"")
        else:
            yaml_output.append("    []")
        yaml_output.append("  react_devDependencies: []")

        return '\n'.join(yaml_output)

    def _get_projects_with_types_from_db(self, user_id: int, redis_manager=None, fallback_roots: List[str] = None) -> List[Dict]:
        """Get projects with their types from database using user_setup"""
        try:
            print(f"🔍 Getting projects with types from DB for user: {user_id}")

            if not redis_manager:
                print("❌ No redis_manager available")
                return None

            # Try to get user_setup from database
            user_setup = self._get_user_setup_from_db(redis_manager, user_id)

            if user_setup:
                projects = []

                # Add React project
                if user_setup.get('react_path'):
                    projects.append({
                        'path': user_setup['react_path'],
                        'type': 'react'
                    })
                    print(f"✅ Found React project: {user_setup['react_path']}")

                # Add Rails project
                if user_setup.get('rails_path'):
                    projects.append({
                        'path': user_setup['rails_path'],
                        'type': 'rails'
                    })
                    print(f"✅ Found Rails project: {user_setup['rails_path']}")

                # Add any additional project paths that might be in user_setup
                additional_paths = [
                    ('python_path', 'python'),
                    ('node_path', 'node'),
                    ('go_path', 'go'),
                    ('java_path', 'java')
                ]

                for path_key, project_type in additional_paths:
                    if user_setup.get(path_key):
                        projects.append({
                            'path': user_setup[path_key],
                            'type': project_type
                        })
                        print(f"✅ Found {project_type} project: {user_setup[path_key]}")

                print(f"✅ Found {len(projects)} projects from user_setup")
                return projects
            else:
                print("❌ No user_setup found in database")
                return None

        except Exception as e:
            print(f"❌ Error getting projects from database: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _get_user_setup_from_db(self, redis_manager, user_id: int) -> Optional[Dict]:
        """Get user_setup from database using available methods"""
        try:
            # Method 1: If redis_manager has direct get_user_setup method
            if hasattr(redis_manager, 'get_user_setup'):
                print("🔍 Using redis_manager.get_user_setup()")
                return redis_manager.get_user_setup(user_id)

            # Method 2: If redis_manager has db connection with get_user_setup
            elif hasattr(redis_manager, 'db') and hasattr(redis_manager.db, 'get_user_setup'):
                print("🔍 Using redis_manager.db.get_user_setup()")
                return redis_manager.db.get_user_setup(user_id)

            # Method 3: If we can create DB connection from db_config
            elif hasattr(redis_manager, 'db_config') and redis_manager.db_config:
                print("🔍 Creating DB connection from db_config")
                try:
                    # Import your actual PostgresDB class
                    from database.postgres_db import PostgresDB  # Adjust import path as needed
                    db = PostgresDB(**(redis_manager.db_config or {}))
                    return db.get_user_setup(user_id)
                except ImportError:
                    print("❌ Could not import PostgresDB")
                    return None

            # Method 4: Check if user_setup is in project structure
            elif hasattr(redis_manager, 'get_project_structure'):
                print("🔍 Checking project structure for user_setup")
                project_structure = redis_manager.get_project_structure("default", user_id)
                if project_structure and 'user_setup' in project_structure:
                    return project_structure['user_setup']

            print("❌ No method available to get user_setup from database")
            return None

        except Exception as e:
            print(f"❌ Error getting user_setup from database: {e}")
            return None

    def _detect_project_type_from_path(self, project_path: str) -> str:
        """Detect project type from path patterns"""
        path_lower = project_path.lower()

        if any(keyword in path_lower for keyword in ['react', 'next', 'vue', 'angular', 'node']):
            return 'react'
        elif any(keyword in path_lower for keyword in ['rails', 'ruby']):
            return 'rails'
        elif any(keyword in path_lower for keyword in ['python', 'django', 'flask']):
            return 'python'
        else:
            return 'unknown'