import os
import json
import requests
import subprocess
import yaml
import re
from typing import List, Dict, Any
from models.database import PostgresDB
from models.redis_manager import MultiProjectRedisManager
from models.file_finder import MultiProjectFileFinder
from models.context_builder import MultiProjectContextBuilder
from models.ollama_analyzer import OllamaAnalyzer
from models.ollama_handler import OllamaQueryHandler

class MultiProjectAIAssistant:
    def __init__(self, project_paths: List[str], redis_config: Dict, db_config: Dict):
        self.project_paths = project_paths
        self.redis_manager = MultiProjectRedisManager(redis_config)
        self.db = PostgresDB(db_config)
        self.file_finder = MultiProjectFileFinder(project_paths)
        self.context_builder = MultiProjectContextBuilder()
        self.ollama = OllamaAnalyzer()
        self.current_model = "qwen3-coder:480b-cloud"

        # Generate a unique project ID based on project paths
        self.project_id = self._generate_project_id()

        # Initialize projects in Redis
        self.redis_manager.store_project_structure(self.project_paths, self.project_id)

    def _generate_project_id(self) -> str:
        """Generate a unique project ID based on project paths"""
        import hashlib
        project_string = "|".join(sorted(self.project_paths))
        return hashlib.md5(project_string.encode()).hexdigest()[:16]

    def initialize_projects(self) -> Dict[str, Any]:
        """Initialize all projects and store their structure"""
        project_data = {}

        for project_path in self.project_paths:
            if not os.path.exists(project_path):
                raise ValueError(f"Project path does not exist: {project_path}")

            # Get project structure
            project_structure = self.file_finder.get_project_structure(project_path)
            project_type = self.file_finder.get_project_type(project_path)

            project_data[project_path] = {
                'type': project_type,
                'structure': project_structure,
                'file_count': len(project_structure)
            }

        # Store in Redis
        self.redis_manager.store_project_structure(self.project_paths, self.project_id)

        return project_data

    def get_project_info(self) -> Dict[str, Any]:
        """Get information about all loaded projects"""
        projects = []
        total_files = 0

        for project_path in self.project_paths:
            project_type = self.file_finder.get_project_type(project_path)
            files = self.file_finder.get_project_structure(project_path)
            file_count = len(files)
            total_files += file_count

            projects.append({
                'root': project_path,
                'type': project_type,
                'file_count': file_count,
                'name': os.path.basename(project_path)
            })

        return {
            'project_id': self.project_id,
            'total_projects': len(projects),
            'total_files': total_files,
            'projects': projects
        }

    def set_model(self, model_name: str):
        """Set the current model to use"""
        self.current_model = model_name
        self.ollama.set_model(model_name)

    def get_available_models(self) -> List[str]:
        """Get list of available Ollama models"""
        try:
            return self.ollama.get_available_models()
        except Exception as e:
            print(f"❌ Error getting available models: {e}")
            return ["qwen3-coder:480b-cloud", "codellama:latest", "llama3:8b"]

    def _build_unified_prompt(self, query: str, context: str, use_auto_generate: bool = True, query_type: str = "standard") -> str:
        """Build unified prompt for all providers"""

        if query_type == "user_context":
            # Use the same prompt structure as OllamaHandler for user context queries
            if use_auto_generate:
                return f"""You are a multi-project AI assistant. You have access to multiple codebases including React and Ruby on Rails projects.

PROJECT CONTEXT:
{context}

USER QUERY: {query}

Based on the user's intent and the existing project structure, generate a comprehensive implementation plan in YAML format.

YAML STRUCTURE:
- For each relevant project, specify:
  - project_path: "actual/project/path"
  - project_type: "react|rails|python|etc"
  - files:
    - path: "full/file/path.js"
      content: |
        complete file content here

- install_commands: [list of terminal commands with cd to project paths]
- packages:
  - rails_gems: [list of gems]
  - react_dependencies: [list of npm packages]

CRITICAL REQUIREMENTS:
1. Analyze the existing project structure and build upon it
2. Create complete, working code implementations
3. Ensure cross-project compatibility
4. Include all necessary imports and dependencies
5. Follow best practices for each technology stack
6. Generate actual file content, not just descriptions
7. Use actual project paths from the context
8. Ensure commands use correct project paths

RESPONSE FORMAT: Return ONLY valid YAML, no markdown formatting or additional text."""
            else:
                return f"""Analyze this multi-project codebase and provide implementation details for: {query}

PROJECT CONTEXT:
{context}

Provide a YAML response with:
- project_path and project_type for each project
- files with complete content
- install_commands with proper cd commands
- packages to install

Focus on practical implementation across all relevant projects."""

        else:  # standard query type
            if use_auto_generate:
                return f"""You are a multi-project AI assistant working with React and Ruby on Rails projects.

AVAILABLE PROJECTS CONTEXT:
{context}

USER QUERY: {query}

Generate a comprehensive YAML implementation plan that includes:

1. File creations/modifications across all relevant projects
2. Complete code implementations with proper syntax
3. Database migrations if needed
4. Package dependencies to install
5. Configuration changes
6. Terminal commands to execute

YAML FORMAT:
projects:
  - project_path: "actual/project/path"
    project_type: "react|rails|python|etc"
    files:
      - path: "full/file/path.js"
        content: |
          complete file content here

install_commands:
  - "cd project/path && command"

packages:
  rails_gems: []
  react_dependencies: []

CRITICAL:
- Analyze existing project structure and build upon it
- Generate working, complete code
- Ensure React and Rails components work together
- Include all necessary imports
- Follow language/framework best practices
- Use actual project paths from the context

Return ONLY valid YAML, no additional text or markdown formatting."""
            else:
                return f"""Analyze this multi-project codebase and provide implementation details for: {query}

PROJECT CONTEXT:
{context}

Provide a YAML response with:
- Files to create/modify with complete content
- Dependencies to add
- Commands to run with proper project paths
- Database changes if needed

Focus on practical implementation across all relevant projects."""

    def _extract_yaml_from_response(self, response: str) -> str:
        """Extract YAML content from model response"""
        # Remove markdown code blocks if present
        if '```yaml' in response:
            response = response.split('```yaml')[1].split('```')[0]
        elif '```' in response:
            response = response.split('```')[1].split('```')[0]

        return response.strip()

    def process_query(self, query: str, session_id: str, user_id: int = None, use_auto_generate: bool = True) -> str:
        """Process a user query and generate YAML response"""
        try:
            print(f"🔍 Processing query: {query}")
            print(f"👤 User ID: {user_id}, Session ID: {session_id}")

            # Build context from all projects
            context = self.context_builder.build_context_from_projects(self.project_paths)

            # Use unified prompt construction
            prompt = self._build_unified_prompt(query, context, use_auto_generate, "standard")

            # Get response from Ollama
            response = self.ollama.analyze_with_prompt(prompt, self.current_model)

            # Extract YAML from response
            yaml_response = self._extract_yaml_from_response(response)

            # Store conversation in database with user_id
            if user_id:
                self.db.store_conversation(user_id, session_id, query, yaml_response, self.current_model, 'ollama')
            else:
                print("⚠️ No user_id provided, conversation not stored in database")

            return yaml_response

        except Exception as e:
            print(f"❌ Error processing query: {e}")
            raise

    def process_with_anthropic(self, query: str, model: str, api_key: str, session_id: str, user_id: int = None, use_auto_generate: bool = True, query_type: str = "standard") -> str:
        """Process query using Anthropic API with unified prompt"""
        try:
            import requests

            # Build context based on query type
            if query_type == "user_context" and user_id:
                context = self._build_context_from_user_projects(user_id, [])
            else:
                context = self.context_builder.build_context_from_projects(self.project_paths)

            # Use unified prompt construction
            prompt = self._build_unified_prompt(query, context, use_auto_generate, query_type)

            # Call Anthropic API
            headers = {
                'x-api-key': api_key,
                'Content-Type': 'application/json',
                'anthropic-version': '2023-06-01'
            }

            payload = {
                'model': model,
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
            yaml_response = result['content'][0]['text']

            # Clean the response
            yaml_response = self._extract_yaml_from_response(yaml_response)

            # Store in database with user_id
            if user_id:
                self.db.store_conversation(user_id, session_id, query, yaml_response, model, 'anthropic')
            else:
                print("⚠️ No user_id provided, conversation not stored in database")

            return yaml_response

        except Exception as e:
            print(f"❌ Error with Anthropic API: {e}")
            raise

    def process_with_openai(self, query: str, model: str, api_key: str, session_id: str, user_id: int = None, use_auto_generate: bool = True, query_type: str = "standard") -> str:
        """Process query using OpenAI API with unified prompt"""
        try:
            # Build context based on query type
            if query_type == "user_context" and user_id:
                context = self._build_context_from_user_projects(user_id, [])
            else:
                context = self.context_builder.build_context_from_projects(self.project_paths)

            # Use unified prompt construction
            prompt = self._build_unified_prompt(query, context, use_auto_generate, query_type)

            # Call OpenAI API
            headers = {
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json'
            }

            payload = {
                'model': model,
                'messages': [
                    {'role': 'system', 'content': 'You are an expert full-stack developer specializing in React and Ruby on Rails. You generate precise YAML implementations for multi-project development.'},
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
            yaml_response = result['choices'][0]['message']['content']

            # Clean the response
            yaml_response = self._extract_yaml_from_response(yaml_response)

            # Store in database with user_id
            if user_id:
                self.db.store_conversation(user_id, session_id, query, yaml_response, model, 'openai')
            else:
                print("⚠️ No user_id provided, conversation not stored in database")

            return yaml_response

        except Exception as e:
            print(f"❌ Error with OpenAI API: {e}")
            raise

    def process_with_openrouter(self, query: str, model: str, api_key: str, session_id: str, user_id: int = None, use_auto_generate: bool = True, query_type: str = "standard") -> str:
        """Process query using OpenRouter API with unified prompt"""
        try:
            # Build context based on query type
            if query_type == "user_context" and user_id:
                context = self._build_context_from_user_projects(user_id, [])
            else:
                context = self.context_builder.build_context_from_projects(self.project_paths)

            # Use unified prompt construction
            prompt = self._build_unified_prompt(query, context, use_auto_generate, query_type)

            # Call OpenRouter API
            headers = {
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json',
                'HTTP-Referer': 'http://localhost:5000',
                'X-Title': 'Multi-Project AI Assistant'
            }

            payload = {
                'model': model,
                'messages': [
                    {'role': 'system', 'content': 'You are an expert full-stack developer specializing in React and Ruby on Rails. You generate precise YAML implementations for multi-project development.'},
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
            yaml_response = result['choices'][0]['message']['content']

            # Clean the response
            yaml_response = self._extract_yaml_from_response(yaml_response)

            # Store in database with user_id
            if user_id:
                self.db.store_conversation(user_id, session_id, query, yaml_response, model, 'openrouter')
            else:
                print("⚠️ No user_id provided, conversation not stored in database")

            return yaml_response

        except Exception as e:
            print(f"❌ Error with OpenRouter API: {e}")
            raise



    def is_new_feature_request(self, requirement) -> bool:
        """
        Check if any component in the requirements has isNewComponent=True.
        Works whether 'requirement' is a dict (with 'requirements' key)
        or a direct list of requirement dicts.
        """


        # Handle both dict and list inputs
        if isinstance(requirement, dict):
            requirements = requirement.get("requirements", [])
        elif isinstance(requirement, list):
            requirements = requirement
        else:
            print("❌ Invalid input type:", type(requirement))
            return False

        for req in requirements:
            if req.get("isNewComponent", False):
                return True
        return False

    def process_query_with_user_context(self, query: str, session_id: str, user_id: int = None,
                                        use_auto_generate: bool = True, project_id: str = None,
                                        model_name: str = None, provider: str = "ollama",
                                        api_key: str = None) -> str:
        try:
            print(f"🔍 Processing user query for user {user_id}")
            print(f"👤 User ID: {user_id}, Session ID: {session_id}")
            print(f"🎯 Project ID: {project_id}, Model: {model_name}, Provider: {provider}")

            if not user_id:
                raise Exception("User ID is required for user-specific queries")

            # Get user's projects from Redis
            user_projects = self.redis_manager.get_user_projects(user_id)
            if not user_projects:
                raise Exception("No projects found for user")

            print(f"📁 Found {len(user_projects)} projects for user {user_id}: {user_projects}")

            # Determine target project
            if project_id and project_id in user_projects:
                target_project_id = project_id
                print(f"🎯 Using specified project: {target_project_id}")
            else:
                target_project_id = self._select_relevant_project(user_projects, query, user_id)
                print(f"🎯 Auto-selected project: {target_project_id}")

            # Determine model to use
            target_model = model_name if model_name else "qwen3-coder:480b-cloud"
            print(f"🤖 Using model: {target_model} with provider: {provider}")

            # Initialize OllamaQueryHandler with provider support
            ollama_handler = OllamaQueryHandler(model_name=target_model, db=self.db)

            if not ollama_handler.model_name:
                raise Exception(f"Model {target_model} is not available")

            # Parse the query
            try:
                if isinstance(query, str):
                    query_data = json.loads(query)
                    if 'message' in query_data:
                        requirement_data = json.loads(query_data['message'])
                    else:
                        requirement_data = query_data
                else:
                    requirement_data = query

                print(f"📋 Parsed requirement data structure")

            except json.JSONDecodeError as e:
                print(f"❌ JSON parsing error: {e}")
                print("⚠️  Query is not JSON, converting to required format...")
                requirement_data = {
                    "feature_request": query,
                    "requirements": [
                        {
                            "component": "AutoGenerated",
                            "requirement": query,
                            "isNewComponent": True,
                            "componentType": "component"
                        }
                    ],
                    "referenceComponents": {},
                    "referencePaths": []
                }

            # Validate the structure
            if not isinstance(requirement_data, dict):
                raise ValueError("Requirement data must be a JSON object")

            if 'requirements' not in requirement_data:
                raise ValueError("Missing 'requirements' field in requirement data")

            feature_request = requirement_data.get('feature_request', '')
            requirements = requirement_data.get('requirements', [])
            reference_components = requirement_data.get('referenceComponents', {})

            #reference_paths = requirement_data.get('referencePaths', [])
            # 🔍 Find full paths of reference components (.ts, .tsx, .js)
            reference_paths = self.redis_manager.find_reference_component_paths(
                reference_components, user_id, target_project_id
            )
            print("📁 Reference component paths resolved:")
            print(reference_paths)

            is_new_component = self.is_new_feature_request(requirements)

            print(f"🎯 Feature request: {feature_request}")
            print(f"📋 Requirements to process: {len(requirements)}")


            # Get project roots - improved logic
            project_roots = []
            project_roots = self.project_paths if self.project_paths else []

            # Method 1: Try to get project structure from Redis
            project_structure = self.redis_manager.get_project_structure(target_project_id, user_id)
            if project_structure:
                print(f"📊 Project structure found: {project_structure}")

                # Handle different possible structures
                if isinstance(project_structure, dict):
                    # Check for project_root key
                    if 'project_root' in project_structure:
                        project_roots.append(project_structure['project_root'])

                    # Check for projects key with nested structure
                    elif 'projects' in project_structure:
                        for project_key, project_data in project_structure['projects'].items():
                            if isinstance(project_data, dict):
                                if 'project_path' in project_data:
                                    project_roots.append(project_data['project_path'])
                                elif 'root' in project_data:
                                    project_roots.append(project_data['root'])

                    # Check if the structure itself contains paths
                    elif any(key in project_structure for key in ['path', 'root', 'project_path']):
                        for key in ['path', 'root', 'project_path']:
                            if key in project_structure:
                                project_roots.append(project_structure[key])
                                break

            # Method 2: If still no roots, try to extract from user_projects
            if not project_roots and user_projects:
                print("🔄 Trying to extract project roots from user_projects...")
                for project_id in user_projects:
                    # Try to get the actual path from Redis or use the ID as fallback
                    project_data = self.redis_manager.get_project_structure(project_id, user_id)
                    if project_data and isinstance(project_data, dict):
                        for key in ['project_root', 'root', 'project_path', 'path']:
                            if key in project_data:
                                project_roots.append(project_data[key])
                                break
                    else:
                        # Use project_id as fallback path
                        project_roots.append(project_id)

            # Method 3: Final fallback - use the original project_paths
            if not project_roots and hasattr(self, 'project_paths'):
                print("🔄 Using original project_paths as fallback...")
                project_roots = self.project_paths.copy()

            print(f"📁 Final project roots: {project_roots}")

            # Get reference components
            all_reference_components = self.redis_manager.get_reference_components(reference_paths, user_id, target_project_id)



            modified_files = []
            packages_to_install = set()

            # Process each requirement - ALL PROVIDERS use the same component modification logic
            for req in requirements:
                component_name = req.get('component')
                requirement_text = req.get('requirement', '')
                is_new_component = is_new_component
                component_type = req.get('componentType', 'component')
                file_path = req.get('filePath')

                print(f"🔧 Processing '{component_name}': {requirement_text} (New: {is_new_component}) with provider: {provider}")

                if not is_new_component:
                    # For existing components
                    print(f"🔍 Looking for existing component: {component_name}")
                    component_file = self.redis_manager.find_component_file(component_name, user_id, target_project_id)

                    if component_file:
                        print(f"✅ Found existing component: {component_file['file_path']}")
                        # ALL PROVIDERS use modify_existing_component_yaml with provider info
                        result = ollama_handler.modify_existing_component_yaml(
                            component_file,
                            requirement_text,
                            all_reference_components,
                            self.redis_manager,
                            user_id,           # Already passing
                            target_project_id, # Already passing
                            provider,
                            target_model,
                            api_key
                        )
                        if result:
                            modified_files.append(result)
                            print(f"✅ Modified existing component: {result['path']}")
                    else:
                        # Component not found, create as new
                        print(f"⚠️  Component '{component_name}' not found in Redis, creating as new")
                        if not file_path:
                            file_path = self._get_default_file_path(component_name, component_type)


                        # ALL PROVIDERS use create_new_component_yaml with provider info
                        result = ollama_handler.create_new_component_yaml(
                            component_name,
                            requirement_text,
                            all_reference_components,
                            file_path,
                            provider,
                            target_model,
                            api_key,
                            self.redis_manager,  # Add this
                            user_id,             # Add this
                            target_project_id    # Add this
                        )
                        if result:
                            modified_files.append(result)
                            print(f"✅ Created new component (not found): {result['path']}")
                else:
                    # Create new component
                    if not file_path:
                        file_path = self._get_default_file_path(component_name, component_type)

                    # ALL PROVIDERS use create_new_component_yaml with provider info

                    result = ollama_handler.create_new_component_yaml(
                        component_name,
                        requirement_text,
                        all_reference_components,
                        file_path,
                        provider,      # Pass provider
                        target_model,  # Pass model name
                        api_key,        # Pass API key
                        self.redis_manager,  # Add this
                        user_id,             # Add this
                        target_project_id    # Add this
                    )
                    if result:
                        modified_files.append(result)
                        #print(f"✅ Created new component: {result['path']}")

            # Generate YAML output with dynamic project paths
            print("🔧 Generating YAML output...")
            #yaml_response = ollama_handler.generate_yaml_output(modified_files, packages_to_install, project_roots)
            yaml_response = result

            # Store conversation in database
            print("💾 Storing conversation in database...")
            self.db.store_conversation(
                user_id,
                session_id,
                query if isinstance(query, str) else json.dumps(query),
                yaml_response,
                target_model,
                provider  # Store the provider used
            )

            print(f"✅ Successfully processed query for user {user_id}, project: {target_project_id}, provider: {provider}")
            return yaml_response

        except Exception as e:
            print(f"❌ Error processing user query with provider {provider}: {e}")
            import traceback
            traceback.print_exc()

            # Store error in database
            try:
                self.db.store_conversation(
                    user_id,
                    session_id,
                    query if isinstance(query, str) else json.dumps(query),
                    f"Error: {str(e)}",
                    model_name or "qwen3-coder:480b-cloud",
                    provider
                )
            except Exception as db_error:
                print(f"❌ Failed to store error in database: {db_error}")
            raise


    def extract_embedded_metadata(self, content):
            """
            Extract embedded YAML metadata (packages/install_commands) from content.
            Returns a tuple: (metadata_dict, cleaned_content)
            """
            # Match YAML section that starts with packages: or install_commands:
            match = re.search(r'(\n?packages:.*|install_commands:.*)', content, re.DOTALL)

            if match:
                yaml_block = match.group(1).strip()
                cleaned_content = content.replace(yaml_block, "").strip()
                try:
                    metadata = yaml.safe_load(yaml_block) or {}
                    return metadata, cleaned_content
                except yaml.YAMLError as e:
                    print(f"❌ Failed to parse embedded metadata: {e}")
                    return {}, cleaned_content

            # If no embedded YAML found
            return {}, content


    def _get_user_active_projects(self, user_id: int) -> List[Dict]:
        """Get active projects and their ports for a specific user from user_projects table"""
        try:
            if not user_id:
                print("⚠️ No user_id provided, using default project paths")
                return []

            # Query to get user's projects with their ports from user_projects table
            query = """
            SELECT id, project_name, project_type, project_path, port_number as port,
                   redis_project_id, created_at
            FROM user_projects
            WHERE user_id = %s
            ORDER BY created_at DESC
            """
            user_projects = self.db.execute_query(query, (user_id,), fetch=True)

            print(f"📋 Found {len(user_projects)} projects for user {user_id}:")
            for project in user_projects:
                print(f"  - {project['project_name']} (Port: {project['port']}, Path: {project['project_path']}, Type: {project['project_type']})")

            return user_projects
        except Exception as e:
            print(f"❌ Error fetching user projects: {e}")
            return []

    def _restart_user_servers(self, user_id: int, results: Dict):
        """Restart servers for user's projects"""
        try:
            user_projects = self._get_user_active_projects(user_id)

            for project in user_projects:
                project_path = project['project_path']
                project_type = project['project_type']
                port = project['port']
                project_name = project['project_name']
                project_id = project['id']

                print(f"\n🔄 Restarting {project_name} ({project_type}) on port {port}...")

                # Kill any existing process on port
                killed = self._kill_process_on_port(port)
                if killed:
                    print(f"✅ Killed existing process on port {port}")

                # Restart based on project type
                success = self._start_project_server(project_path, project_type, port, project_name, project_id, user_id)

                if success:
                    results['servers_restarted'].append({
                        'id': project_id,
                        'name': project_name,
                        'path': project_path,
                        'port': port,
                        'type': project_type
                    })
                    print(f"✅ Successfully restarted {project_name} on port {port}")
                else:
                    error_msg = f"Failed to restart {project_name} on port {port}"
                    results['server_errors'].append(error_msg)
                    print(f"❌ {error_msg}")

        except Exception as e:
            error_msg = f"Error restarting user servers: {e}"
            results['server_errors'].append(error_msg)
            print(f"❌ {error_msg}")

    def _start_project_server(self, project_path: str, project_type: str, port: int,
                             project_name: str, project_id: int, user_id: int) -> bool:
        """Start project server based on project type and store process info"""
        try:
            if not os.path.exists(project_path):
                print(f"❌ Project path does not exist: {project_path}")
                return False

            # Determine start command based on project type
            start_cmd = None
            if project_type.lower() == 'react':
                # Check if it's a React project
                if os.path.exists(os.path.join(project_path, 'package.json')):
                    start_cmd = f"npm start -- --port {port}"
                else:
                    print(f"❌ Not a valid React project: {project_path}")
                    return False

            elif project_type.lower() in ('node', 'express', 'javascript'):
                # Check if it's a Node.js project
                if os.path.exists(os.path.join(project_path, 'package.json')):
                    # Try different entry points
                    if os.path.exists(os.path.join(project_path, 'server.js')):
                        start_cmd = f"node server.js --port {port}"
                    elif os.path.exists(os.path.join(project_path, 'app.js')):
                        start_cmd = f"node app.js --port {port}"
                    elif os.path.exists(os.path.join(project_path, 'index.js')):
                        start_cmd = f"node index.js --port {port}"
                    else:
                        # Use npm start if available
                        start_cmd = f"npm start -- --port {port}"
                else:
                    print(f"❌ Not a valid Node.js project: {project_path}")
                    return False

            elif project_type.lower() == 'rails':
                # Check if it's a Rails project
                if os.path.exists(os.path.join(project_path, 'Gemfile')):
                    start_cmd = f"bundle exec rails s -p {port} -d"  # -d for daemon mode
                else:
                    print(f"❌ Not a valid Rails project: {project_path}")
                    return False

            elif project_type.lower() in ('python', 'flask', 'django'):
                # Check if it's a Python project
                if os.path.exists(os.path.join(project_path, 'requirements.txt')):
                    if os.path.exists(os.path.join(project_path, 'app.py')):
                        start_cmd = f"python app.py --port {port}"
                    elif os.path.exists(os.path.join(project_path, 'main.py')):
                        start_cmd = f"python main.py --port {port}"
                    elif os.path.exists(os.path.join(project_path, 'manage.py')):
                        start_cmd = f"python manage.py runserver {port}"
                else:
                    print(f"❌ Not a valid Python project: {project_path}")
                    return False
            else:
                print(f"⚠️ Unknown project type: {project_type}")
                return False

            # Start the server
            print(f"🚀 Starting {project_type} server: {start_cmd}")
            process = subprocess.Popen(
                start_cmd,
                shell=True,
                cwd=project_path,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True  # Don't let the parent process die with children
            )

            # Store process info in database
            self._store_process_info_db(project_id, user_id, process.pid, port, project_path, start_cmd)

            # Wait a bit to see if the process starts successfully
            import time
            time.sleep(3)

            # Check if process is still running
            if process.poll() is None:
                print(f"✅ Server started successfully (PID: {process.pid})")
                return True
            else:
                # Process died immediately, check error
                stdout, stderr = process.communicate()
                error_output = stderr.decode() if stderr else stdout.decode()
                print(f"❌ Server failed to start. Error: {error_output}")

                # Store error in database
                self._store_server_error(project_id, user_id, error_output)
                return False

        except Exception as e:
            print(f"❌ Error starting server for {project_name}: {e}")
            # Store error in database
            self._store_server_error(project_id, user_id, str(e))
            return False

    def _store_process_info_db(self, project_id: int, user_id: int, pid: int, port: int,
                              project_path: str, command: str):
        """Store process information in database"""
        try:
            # Create a new table for process tracking if it doesn't exist
            create_table_query = """
            CREATE TABLE IF NOT EXISTS project_processes (
                id SERIAL PRIMARY KEY,
                project_id INTEGER REFERENCES user_projects(id) ON DELETE CASCADE,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                pid INTEGER NOT NULL,
                port INTEGER NOT NULL,
                project_path VARCHAR(500) NOT NULL,
                start_command TEXT NOT NULL,
                start_time TIMESTAMP DEFAULT NOW(),
                is_active BOOLEAN DEFAULT TRUE
            )
            """
            self.db.execute_query(create_table_query)

            # Insert process info
            insert_query = """
            INSERT INTO project_processes
            (project_id, user_id, pid, port, project_path, start_command, start_time, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, NOW(), TRUE)
            """
            self.db.execute_query(insert_query,
                                (project_id, user_id, pid, port, project_path, command))

            print(f"💾 Stored process info for PID {pid} in database")

        except Exception as e:
            print(f"⚠️ Error storing process info in database: {e}")

    def _store_server_error(self, project_id: int, user_id: int, error_message: str):
        """Store server error in database"""
        try:
            # Create a new table for server errors if it doesn't exist
            create_table_query = """
            CREATE TABLE IF NOT EXISTS server_errors (
                id SERIAL PRIMARY KEY,
                project_id INTEGER REFERENCES user_projects(id) ON DELETE CASCADE,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                error_message TEXT NOT NULL,
                occurred_at TIMESTAMP DEFAULT NOW()
            )
            """
            self.db.execute_query(create_table_query)

            # Insert error info
            insert_query = """
            INSERT INTO server_errors (project_id, user_id, error_message, occurred_at)
            VALUES (%s, %s, %s, NOW())
            """
            self.db.execute_query(insert_query, (project_id, user_id, error_message))

            print(f"💾 Stored server error for project {project_id}")

        except Exception as e:
            print(f"⚠️ Error storing server error in database: {e}")

    def get_active_processes(self, user_id: int = None, project_id: int = None) -> List[Dict]:
        """Get active processes from database"""
        try:
            query = """
            SELECT pp.id, pp.pid, pp.port, pp.project_path, pp.start_command, pp.start_time,
                   up.project_name, up.project_type
            FROM project_processes pp
            JOIN user_projects up ON pp.project_id = up.id
            WHERE pp.is_active = TRUE
            """

            params = []
            if user_id:
                query += " AND pp.user_id = %s"
                params.append(user_id)
            if project_id:
                query += " AND pp.project_id = %s"
                params.append(project_id)

            query += " ORDER BY pp.start_time DESC"

            return self.db.execute_query(query, tuple(params), fetch=True)

        except Exception as e:
            print(f"❌ Error fetching active processes: {e}")
            return []

    def stop_project_server(self, user_id: int, project_id: int) -> bool:
        """Stop a specific project server"""
        try:
            # Get active process for this project
            processes = self.get_active_processes(user_id, project_id)
            if not processes:
                print(f"⚠️ No active process found for project {project_id}")
                return False

            process_info = processes[0]
            pid = process_info['pid']
            port = process_info['port']

            # Kill the process
            killed = self._kill_process_on_port(port)
            if killed:
                # Update database
                update_query = """
                UPDATE project_processes
                SET is_active = FALSE
                WHERE project_id = %s AND user_id = %s AND is_active = TRUE
                """
                self.db.execute_query(update_query, (project_id, user_id))
                print(f"✅ Stopped server for project {project_id} (PID: {pid})")
                return True
            else:
                print(f"❌ Failed to stop server for project {project_id}")
                return False

        except Exception as e:
            print(f"❌ Error stopping project server: {e}")
            return False

    def apply_changes(self, yaml_response: str, user_id: int = None) -> Dict[str, Any]:
        """Apply dynamic YAML changes to local project structure and restart active servers for specific user"""
        import yaml, os, subprocess, sys, traceback, signal, psutil
        from typing import Any, Dict

        results = {
            'files_created': [],
            'files_updated': [],
            'files_failed': [],
            'packages_installed': [],
            'install_output': [],
            'commands_executed': [],
            'install_logs': [],
            'servers_restarted': [],
            'server_errors': []
        }

        try:
            yaml_response = self.sanitize_yaml_response(yaml_response)
            changes = yaml.safe_load(yaml_response)
            if not changes or 'projects' not in changes:
                return {'error': 'Invalid or empty YAML response'}

            print(f"🔧 Parsed YAML with {len(changes['projects'])} project(s)")

            # Get user's projects and their ports from database
            user_projects = self._get_user_active_projects(user_id)
            print(f"🔍 Found {len(user_projects)} projects for user {user_id}")

            for project_data in changes['projects']:
                project_path = project_data.get('project_path', '.')
                project_type = project_data.get('project_type', 'unknown')

                # Find matching user project
                user_project = None
                for up in user_projects:
                    if up['project_path'] == project_path or up['project_name'] in project_path:
                        user_project = up
                        break

                if not user_project:
                    print(f"⚠️ Project {project_path} not found in user's projects, skipping...")
                    continue

                os.makedirs(project_path, exist_ok=True)

                print(f"\n🚀 Processing project: {project_path} ({project_type})")

                # 1️⃣ Process each file
                for file_info in project_data.get('files', []):
                    try:
                        rel_path = file_info['path']
                        content = file_info.get('content', '')
                        full_path = os.path.join(project_path, rel_path)
                        os.makedirs(os.path.dirname(full_path), exist_ok=True)

                        if os.path.exists(full_path):
                            results['files_updated'].append(full_path)
                            action = "Updated"
                        else:
                            results['files_created'].append(full_path)
                            action = "Created"

                        with open(full_path, 'w', encoding='utf-8') as f:
                            f.write(content)

                        print(f"✅ {action} file: {full_path}")
                    except Exception as e:
                        err = f"{file_info.get('path', 'unknown')}: {e}"
                        results['files_failed'].append(err)
                        print(f"❌ Failed to write file: {err}")

                # 2️⃣ Handle dependency installation
                install_data = project_data.get('install_commands', {})
                if install_data:
                    print(f"📦 Found install commands for {project_path}")
                    for cmd_type, deps in install_data.items():
                        if not deps:
                            continue
                        deps_str = ' '.join(deps)
                        cmd = 'npm install'
                        if cmd_type == 'react_devDependencies':
                            cmd = 'npm install -D'
                        try:
                            print(f"🔧 Running: {cmd} {deps_str}")
                            result = subprocess.run(
                                f'{cmd} {deps_str}', shell=True, cwd=project_path,
                                capture_output=True, text=True, timeout=300
                            )
                            if result.returncode == 0:
                                results['packages_installed'].extend(deps)
                                results['install_output'].append(f"✅ Installed {cmd_type}: {deps_str}")
                            else:
                                results['files_failed'].append(f"❌ {cmd_type} failed: {result.stderr}")
                        except Exception as e:
                            results['files_failed'].append(f"{cmd_type} failed: {str(e)}")

            # 3️⃣ Redis structure update
            try:
                if hasattr(self, 'redis_manager') and user_id:
                    # Get user's project paths for Redis update
                    user_project_paths = [up['project_path'] for up in user_projects]
                    self.redis_manager.store_project_structure(user_project_paths, f"user_{user_id}")
                    print("✅ Project structure updated in Redis")
            except Exception as e:
                print(f"⚠️ Redis update skipped: {e}")

            # 4️⃣ Summary before restart
            print("\n📊 Summary:")
            print(f"  ➕ Files created: {len(results['files_created'])}")
            print(f"  ♻️ Files updated: {len(results['files_updated'])}")
            print(f"  📦 Packages installed: {len(results['packages_installed'])}")

            # 5️⃣ Restart servers for user's projects
            if user_id:
                print(f"\n🔁 Restarting servers for user {user_id}...")
                self._restart_user_servers(user_id, results)

            return results

        except Exception as e:
            traceback.print_exc()
            return {'error': str(e)}

    def rollback_changes(self, backup_data: Dict, user_id: int = None) -> Dict[str, Any]:
        """Rollback changes and restart servers for user's projects"""
        results = {
            'files_restored': [],
            'files_failed': [],
            'servers_restarted': [],
            'rollback_errors': []
        }

        try:
            print(f"🔄 Rolling back changes for user {user_id}...")

            # Restore files from backup
            for file_info in backup_data.get('backup_files', []):
                try:
                    file_path = file_info['path']
                    original_content = file_info['original_content']

                    # Write original content back
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(original_content)

                    results['files_restored'].append(file_path)
                    print(f"✅ Restored file: {file_path}")

                except Exception as e:
                    error_msg = f"{file_info.get('path', 'unknown')}: {e}"
                    results['files_failed'].append(error_msg)
                    print(f"❌ Failed to restore file: {error_msg}")

            # Restart user's servers after rollback
            if user_id:
                print(f"🔁 Restarting servers after rollback for user {user_id}...")
                self._restart_user_servers(user_id, results)

            return results

        except Exception as e:
            error_msg = f"Rollback failed: {e}"
            results['rollback_errors'].append(error_msg)
            print(f"❌ {error_msg}")
            return results



    def sanitize_yaml_response(self, yaml_str: str) -> str:
        """
        Safely cleans YAML for parsing while preserving code syntax such as
        template literals (backticks) and multi-line block strings.
        Fixes @tokens, URLs, and unquoted paths, without corrupting code content.
        """
        # Split YAML into lines for more granular processing
        lines = yaml_str.splitlines()
        cleaned_lines = []
        inside_block = False  # To detect content: | blocks

        for line in lines:
            stripped = line.strip()

            # Detect start or end of block strings (like "content: |")
            if re.match(r'.*:\s*\|', line):
                inside_block = True
                cleaned_lines.append(line)
                continue

            # Once inside a block, just preserve until indentation ends
            if inside_block:
                if not line.startswith(' '):  # end of block
                    inside_block = False
                cleaned_lines.append(line)
                continue

            # 1️⃣ Quote npm package names starting with @
            line = re.sub(r'(^\s*-\s*)(@[\w/.-]+)', r'\1"\2"', line)
            line = re.sub(r'(^\s*)(@[\w/.-]+)(:)', r'\1"\2"\3', line)

            # 2️⃣ Quote URLs
            line = re.sub(r'(^\s*-\s*)(https?://[^\s]+)', r'\1"\2"', line)
            line = re.sub(r'(:\s*)(https?://[^\s]+)', r'\1"\2"', line)

            # 3️⃣ Quote Windows-style paths like C:\...
            line = re.sub(r'([A-Za-z]):\\', r'"\1:\\', line)

            # 4️⃣ Quote strings with YAML-breaking characters (but not inside content blocks)
            if not inside_block:
                line = re.sub(
                    r'(^\s*-\s*)([^"\n]+[{}\[\]#][^"\n]*)$',
                    r'\1"\2"',
                    line
                )

            cleaned_lines.append(line)

        yaml_str = "\n".join(cleaned_lines)
        yaml_str = yaml_str.replace('\r\n', '\n')

        return yaml_str



    def _add_to_gemfile(self, project_path: str, gem_name: str):
        """Add gem to Gemfile in Rails project - IMPROVED VERSION"""
        gemfile_path = os.path.join(project_path, 'Gemfile')

        try:
            # Check if gem already exists in Gemfile
            gem_exists = False
            if os.path.exists(gemfile_path):
                with open(gemfile_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    # Simple check if gem is already present
                    if f"gem '{gem_name}'" in content or f'gem "{gem_name}"' in content:
                        gem_exists = True
                        print(f"ℹ️  Gem '{gem_name}' already exists in Gemfile")

            # Add gem if it doesn't exist
            if not gem_exists:
                if os.path.exists(gemfile_path):
                    # Append to existing Gemfile
                    with open(gemfile_path, 'a', encoding='utf-8') as f:
                        f.write(f"\ngem '{gem_name}'")
                    print(f"✅ Added gem '{gem_name}' to existing Gemfile")
                else:
                    # Create new Gemfile
                    with open(gemfile_path, 'w', encoding='utf-8') as f:
                        f.write(f"source 'https://rubygems.org'\n\ngem '{gem_name}'\n")
                    print(f"✅ Created new Gemfile with gem '{gem_name}'")

        except Exception as e:
            print(f"❌ Error adding gem to Gemfile: {e}")
            raise

    def _find_project_path(self, project_name: str) -> str:
        """Find the actual project path from project name in YAML"""
        for project_path in self.project_paths:
            if project_name.lower() in project_path.lower() or \
               project_name.lower() in os.path.basename(project_path).lower():
                return project_path
        return None





    def _get_default_file_path(self, component_name: str, component_type: str) -> str:
        """Get default file path based on component type"""
        if component_type == 'page':
            return f"src/pages/{component_name}.js"
        elif component_type == 'layout':
            return f"src/layouts/{component_name}.js"
        elif component_type == 'service':
            return f"src/services/{component_name}.js"
        elif component_type == 'util':
            return f"src/utils/{component_name}.js"
        else:
            return f"src/components/{component_name}.js"

    def _build_context_from_user_projects(self, user_id: int, project_ids: List[str]) -> str:
        """Build context from user's projects stored in Redis"""
        context_parts = []

        for project_id in project_ids:
            # Get project structure
            project_structure = self.redis_manager.get_project_structure(project_id, user_id)
            if not project_structure:
                continue

            context_parts.append(f"PROJECT: {project_id}")
            context_parts.append(f"Type: {project_structure.get('project_type', 'unknown')}")
            context_parts.append(f"Root: {project_structure.get('project_root', 'unknown')}")
            context_parts.append("Files:")

            # Get project files
            files = self.redis_manager.get_project_files(user_id, project_id)
            for file_meta in files[:50]:  # Limit to 50 files per project for context
                file_content = self.redis_manager.get_file_content(user_id, project_id, file_meta['path'])
                if file_content:
                    context_parts.append(f"--- {file_meta['path']} ---")
                    context_parts.append(file_content[:1000])  # Limit content length

            context_parts.append("")  # Empty line between projects

        return "\n".join(context_parts)

    def _select_relevant_project(self, user_projects: list, query: str, user_id: int) -> str:
        """Select the most relevant project based on query context"""
        # Priority 1: Look for projects with names that might match the context
        query_lower = query.lower()

        # Check for common project types in query
        if any(keyword in query_lower for keyword in ['api', 'backend', 'server']):
            api_projects = [p for p in user_projects if 'api' in p.lower()]
            if api_projects:
                return api_projects[0]

        if any(keyword in query_lower for keyword in ['app', 'frontend', 'ui', 'component']):
            app_projects = [p for p in user_projects if 'app' in p.lower()]
            if app_projects:
                return app_projects[0]

        # Priority 2: Use the most recently created project (assuming timestamp in name)
        try:
            # Extract timestamps from project names if they follow your pattern
            projects_with_times = []
            for project in user_projects:
                # Extract numbers from project name (assuming they might be timestamps)
                numbers = re.findall(r'\d+', project)
                if numbers:
                    latest_num = max(map(int, numbers))
                    projects_with_times.append((project, latest_num))

            if projects_with_times:
                projects_with_times.sort(key=lambda x: x[1], reverse=True)
                return projects_with_times[0][0]
        except:
            pass

        # Priority 3: Just return the first project
        return user_projects[0]

    def get_conversation_history(self, user_id: int, session_id: str, limit: int = 10) -> List[Dict]:
        """Get conversation history for a session - FIXED VERSION"""
        return self.db.get_conversation_history(user_id, session_id, limit)

    def search_in_user_projects(self, user_id: int, query: str) -> List[Dict]:
        """Search for content in user's Redis-stored projects"""
        return self.redis_manager.search_in_user_projects(user_id, query)

    def get_all_conversations(self, user_id: int, limit: int = 50) -> List[Dict]:
        """Get all conversations across all sessions - FIXED VERSION"""
        return self.db.get_all_conversations(user_id, limit)