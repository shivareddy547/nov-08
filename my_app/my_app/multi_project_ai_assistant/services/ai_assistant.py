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
import threading
import psutil
import time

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

    # ... (keep your existing process_with_anthropic, process_with_openai, process_with_openrouter methods)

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

            reference_paths = self.redis_manager.find_reference_component_paths(
                reference_components, user_id, target_project_id
            )
            print("📁 Reference component paths resolved:")
            print(reference_paths)

            is_new_component = self.is_new_feature_request(requirements)

            print(f"🎯 Feature request: {feature_request}")
            print(f"📋 Requirements to process: {len(requirements)}")

            # Get project roots
            project_roots = self.project_paths if self.project_paths else []

            # Method 1: Try to get project structure from Redis
            project_structure = self.redis_manager.get_project_structure(target_project_id, user_id)
            if project_structure:
                print(f"📊 Project structure found: {project_structure}")

                # Handle different possible structures
                if isinstance(project_structure, dict):
                    if 'project_root' in project_structure:
                        project_roots.append(project_structure['project_root'])
                    elif 'projects' in project_structure:
                        for project_key, project_data in project_structure['projects'].items():
                            if isinstance(project_data, dict):
                                if 'project_path' in project_data:
                                    project_roots.append(project_data['project_path'])
                                elif 'root' in project_data:
                                    project_roots.append(project_data['root'])
                    elif any(key in project_structure for key in ['path', 'root', 'project_path']):
                        for key in ['path', 'root', 'project_path']:
                            if key in project_structure:
                                project_roots.append(project_structure[key])
                                break

            # Method 2: If still no roots, try to extract from user_projects
            if not project_roots and user_projects:
                print("🔄 Trying to extract project roots from user_projects...")
                for project_id in user_projects:
                    project_data = self.redis_manager.get_project_structure(project_id, user_id)
                    if project_data and isinstance(project_data, dict):
                        for key in ['project_root', 'root', 'project_path', 'path']:
                            if key in project_data:
                                project_roots.append(project_data[key])
                                break
                    else:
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

            # Process each requirement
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
                        result = ollama_handler.modify_existing_component_yaml(
                            component_file,
                            requirement_text,
                            all_reference_components,
                            self.redis_manager,
                            user_id,
                            target_project_id,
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

                        result = ollama_handler.create_new_component_yaml(
                            component_name,
                            requirement_text,
                            all_reference_components,
                            file_path,
                            provider,
                            target_model,
                            api_key,
                            self.redis_manager,
                            user_id,
                            target_project_id
                        )
                        if result:
                            modified_files.append(result)
                            print(f"✅ Created new component (not found): {result['path']}")
                else:
                    # Create new component
                    if not file_path:
                        file_path = self._get_default_file_path(component_name, component_type)

                    result = ollama_handler.create_new_component_yaml(
                        component_name,
                        requirement_text,
                        all_reference_components,
                        file_path,
                        provider,
                        target_model,
                        api_key,
                        self.redis_manager,
                        user_id,
                        target_project_id
                    )
                    if result:
                        modified_files.append(result)

            # Generate YAML output
            print("🔧 Generating YAML output...")
            yaml_response = result

            # Store conversation in database
            print("💾 Storing conversation in database...")
            self.db.store_conversation(
                user_id,
                session_id,
                query if isinstance(query, str) else json.dumps(query),
                yaml_response,
                target_model,
                provider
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

    def _execute_silent_command(self, cmd: str, cwd: str = None, timeout: int = 300) -> Dict[str, Any]:
        """Execute a command silently and return results"""
        try:
            result = subprocess.run(
                cmd,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return {
                'success': result.returncode == 0,
                'stdout': result.stdout,
                'stderr': result.stderr,
                'returncode': result.returncode
            }
        except subprocess.TimeoutExpired:
            return {'success': False, 'error': 'Command timed out'}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def apply_changes(self, yaml_response: str, user_id: int = None) -> Dict[str, Any]:
        """Apply dynamic YAML changes to local project structure and restart active servers - FIXED VERSION"""
        results = {
            'files_created': [],
            'files_updated': [],
            'files_failed': [],
            'packages_installed': [],
            'install_output': [],
            'commands_executed': [],
            'install_logs': [],
            'servers_restarted': [],
            'server_errors': [],
            'user_id': user_id
        }

        try:
            if user_id:
                print(f"👤 Applying changes for user {user_id}")

            # Clean and parse YAML
            yaml_response = self.sanitize_yaml_response(yaml_response)
            changes = yaml.safe_load(yaml_response)

            if not changes:
                return {'error': 'Invalid or empty YAML response'}

            print(f"🔧 Parsed YAML changes")

            # Handle both direct projects list and nested projects structure
            projects_data = changes.get('projects', [])
            if not projects_data and isinstance(changes, list):
                projects_data = changes

            if not projects_data:
                return {'error': 'No projects found in YAML'}

            print(f"📁 Found {len(projects_data)} project(s) to process")

            # Phase 1: Apply file changes
            for project_data in projects_data:
                if not isinstance(project_data, dict):
                    continue

                project_path = project_data.get('project_path', '.')
                project_type = project_data.get('project_type', 'unknown')

                # Normalize project path
                project_path = os.path.abspath(project_path)
                os.makedirs(project_path, exist_ok=True)

                print(f"📂 Processing project: {project_path}")

                # Process each file
                for file_info in project_data.get('files', []):
                    try:
                        rel_path = file_info['path']
                        content = file_info.get('content', '')
                        full_path = os.path.join(project_path, rel_path)

                        # Create directory if it doesn't exist
                        os.makedirs(os.path.dirname(full_path), exist_ok=True)

                        # Check if file exists to determine action
                        file_exists = os.path.exists(full_path)

                        with open(full_path, 'w', encoding='utf-8') as f:
                            f.write(content)

                        if file_exists:
                            results['files_updated'].append(full_path)
                            print(f"✅ Updated: {rel_path}")
                        else:
                            results['files_created'].append(full_path)
                            print(f"✅ Created: {rel_path}")

                    except Exception as e:
                        error_msg = f"{file_info.get('path', 'unknown')}: {e}"
                        results['files_failed'].append(error_msg)
                        print(f"❌ Failed: {error_msg}")

                # 🔧 FIXED: Process install commands and packages
                self._process_install_commands(project_path, project_data, results)

            # Phase 2: Restart servers
            if user_id:
                print(f"🔄 Restarting servers for user {user_id}...")
                self._silent_restart_user_servers(user_id, results)
            else:
                print("ℹ️ No user_id provided, skipping server restart")

            return results

        except Exception as e:
            error_msg = f"Apply changes failed: {e}"
            print(f"❌ {error_msg}")
            results['server_errors'].append(error_msg)
            import traceback
            traceback.print_exc()
            return results

    def _process_install_commands(self, project_path: str, project_data: Dict, results: Dict):
        """Process install commands and packages from project data"""
        try:
            # Process install_commands as list
            install_commands = project_data.get('install_commands', [])
            if isinstance(install_commands, list):
                for cmd in install_commands:
                    if cmd and isinstance(cmd, str):
                        print(f"📦 Running: {cmd}")
                        result = self._execute_silent_command(cmd, project_path)

                        if result['success']:
                            results['install_output'].append(f"✅ {cmd}")
                            results['packages_installed'].append(cmd)
                            results['commands_executed'].append(cmd)
                            print(f"✅ Success: {cmd}")
                        else:
                            error_msg = f"❌ {cmd}: {result.get('stderr') or result.get('error', 'Unknown error')}"
                            results['install_logs'].append(error_msg)
                            print(error_msg)

            # Process packages section
            packages = project_data.get('packages', {})
            if isinstance(packages, dict):
                # React dependencies
                react_deps = packages.get('react_dependencies', [])
                if react_deps:
                    deps_str = ' '.join(react_deps)
                    npm_cmd = f"npm install {deps_str}"
                    print(f"📦 Installing React deps: {deps_str}")

                    result = self._execute_silent_command(npm_cmd, project_path)
                    if result['success']:
                        results['packages_installed'].extend(react_deps)
                        results['commands_executed'].append(npm_cmd)
                        results['install_output'].append(f"✅ {npm_cmd}")
                        print(f"✅ Installed React dependencies")
                    else:
                        error_msg = f"❌ React deps failed: {result.get('stderr') or result.get('error', 'Unknown error')}"
                        results['install_logs'].append(error_msg)
                        print(error_msg)

                # Rails gems
                rails_gems = packages.get('rails_gems', [])
                if rails_gems:
                    for gem in rails_gems:
                        self._add_to_gemfile(project_path, gem)
                    bundle_result = self._execute_silent_command("bundle install", project_path)
                    if bundle_result['success']:
                        results['packages_installed'].extend(rails_gems)
                        results['commands_executed'].append("bundle install")
                        print(f"✅ Installed Rails gems")

        except Exception as e:
            error_msg = f"❌ Package processing failed: {e}"
            results['install_logs'].append(error_msg)
            print(error_msg)

    def _silent_restart_user_servers(self, user_id: int, results: Dict):
        """Silently restart all user servers"""
        try:
            user_projects = self._get_user_active_projects(user_id)
            if not user_projects:
                print(f"⚠️ No projects found for user {user_id}")
                return

            print(f"🔄 Silently restarting {len(user_projects)} servers...")

            for project in user_projects:
                project_path = project['project_path']
                project_type = project['project_type']
                port = project['port']
                project_name = project['project_name']
                project_id = project['id']

                print(f"🔧 Restarting {project_name} on port {port}...")

                # Kill existing process
                self._kill_process_on_port(port)
                time.sleep(1)

                # Restart server
                success = self._silent_start_project_server(
                    project_path, project_type, port, project_name, project_id, user_id
                )

                if success:
                    results['servers_restarted'].append({
                        'id': project_id,
                        'name': project_name,
                        'path': project_path,
                        'port': port,
                        'type': project_type
                    })
                    print(f"✅ Restarted {project_name}")
                else:
                    error_msg = f"Failed to restart {project_name}"
                    results['server_errors'].append(error_msg)
                    print(f"❌ {error_msg}")

        except Exception as e:
            error_msg = f"Server restart error: {e}"
            results['server_errors'].append(error_msg)
            print(f"❌ {error_msg}")

    def _silent_start_project_server(self, project_path: str, project_type: str, port: int,
                                   project_name: str, project_id: int, user_id: int) -> bool:
        """Silently start a project server"""
        try:
            if not os.path.exists(project_path):
                return False

            start_cmd = self._get_start_command_for_project(project_type, port, project_path)
            if not start_cmd:
                return False

            # Start process in background
            env = os.environ.copy()
            env['PORT'] = str(port)

            process = subprocess.Popen(
                start_cmd,
                shell=True,
                cwd=project_path,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True
            )

            # Store process info
            self._store_process_info_db(project_id, user_id, process.pid, port, project_path, start_cmd)

            # Wait and check if process is running
            time.sleep(3)
            if process.poll() is None:
                return True
            else:
                return False

        except Exception:
            return False

    def rollback_changes(self, backup_data: Dict, user_id: int = None) -> Dict[str, Any]:
        """Rollback changes and restart servers for user's projects - FIXED VERSION"""
        results = {
            'files_restored': [],
            'files_failed': [],
            'servers_restarted': [],
            'rollback_errors': [],
            'git_operations': [],
            'server_errors': []
        }

        try:
            print(f"🔄 Rolling back changes for user {user_id}...")

            # Get user's projects
            user_projects = self._get_user_active_projects(user_id)
            if not user_projects:
                results['rollback_errors'].append("No projects found for user")
                return results

            # Execute git operations in each project directory
            for project in user_projects:
                project_path = project['project_path']
                project_name = project['project_name']

                if not os.path.exists(project_path):
                    continue

                print(f"🔄 Rolling back: {project_name}")

                # Check if it's a git repository
                git_dir = os.path.join(project_path, '.git')
                if not os.path.exists(git_dir):
                    continue

                # Execute git operations silently
                git_commands = [
                    ('git checkout .', 'discarded local changes'),
                    ('git clean -fd', 'removed untracked files')
                ]

                for cmd, description in git_commands:
                    result = self._execute_silent_command(cmd, project_path)
                    if result['success']:
                        results['git_operations'].append(f'{cmd} - {description} in {project_name}')
                        print(f"✅ {description} in {project_name}")
                    else:
                        error_msg = f"{cmd} failed in {project_name}"
                        results['rollback_errors'].append(error_msg)
                        print(f"❌ {error_msg}")

            # Restore files from backup
            for file_info in backup_data.get('backup_files', []):
                try:
                    file_path = file_info['path']
                    original_content = file_info['original_content']

                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(original_content)

                    results['files_restored'].append(file_path)
                    print(f"✅ Restored: {file_path}")

                except Exception as e:
                    error_msg = f"{file_info.get('path', 'unknown')}: {e}"
                    results['files_failed'].append(error_msg)
                    print(f"❌ Failed to restore: {error_msg}")

            # Restart servers after rollback
            if user_id:
                print(f"🔄 Restarting servers after rollback...")
                self._silent_restart_user_servers(user_id, results)

            return results

        except Exception as e:
            error_msg = f"Rollback failed: {e}"
            results['rollback_errors'].append(error_msg)
            print(f"❌ {error_msg}")
            import traceback
            traceback.print_exc()
            return results

    def _kill_process_on_port(self, port: int) -> bool:
        """Kill process running on specific port - SILENT VERSION"""
        try:
            # Method 1: Use lsof (Linux/Mac)
            try:
                result = subprocess.run(
                    f"lsof -ti:{port}",
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                if result.returncode == 0 and result.stdout.strip():
                    pids = [pid.strip() for pid in result.stdout.strip().split('\n') if pid.strip()]
                    for pid in pids:
                        try:
                            subprocess.run(f"kill -9 {pid}", shell=True, capture_output=True, timeout=3)
                        except:
                            continue
                    return True
            except:
                pass

            # Method 2: Use psutil as fallback
            try:
                for proc in psutil.process_iter(['pid', 'connections']):
                    try:
                        connections = proc.connections()
                        for conn in connections:
                            if hasattr(conn, 'laddr') and hasattr(conn.laddr, 'port'):
                                if conn.laddr.port == port:
                                    proc.kill()
                                    proc.wait(timeout=3)
                                    return True
                    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                        continue
            except:
                pass

            return False

        except Exception:
            return False

    def _get_start_command_for_project(self, project_type: str, port: int, project_path: str) -> str:
        """Get the appropriate start command for the specific project type and path"""
        project_type = project_type.lower()

        try:
            if project_type == 'react':
                package_json_path = os.path.join(project_path, 'package.json')
                if os.path.exists(package_json_path):
                    try:
                        with open(package_json_path, 'r') as f:
                            package_json = json.load(f)
                            scripts = package_json.get('scripts', {})

                            if 'dev' in scripts:
                                return f"npm run dev -- --port {port}"
                            elif 'start' in scripts:
                                return f"npm start -- --port {port}"
                    except:
                        pass
                return f"npm start -- --port {port}"

            elif project_type in ['rails', 'ruby_on_rails']:
                return f"bundle exec rails server -p {port}"

            elif project_type in ['node', 'express', 'nodejs']:
                package_json_path = os.path.join(project_path, 'package.json')
                if os.path.exists(package_json_path):
                    try:
                        with open(package_json_path, 'r') as f:
                            package_json = json.load(f)
                            scripts = package_json.get('scripts', {})

                            if 'dev' in scripts:
                                return f"npm run dev"
                            elif 'start' in scripts:
                                return f"npm start"
                    except:
                        pass

                if os.path.exists(os.path.join(project_path, 'server.js')):
                    return f"node server.js"
                elif os.path.exists(os.path.join(project_path, 'app.js')):
                    return f"node app.js"
                else:
                    return f"npm start"

            elif project_type == 'django':
                return f"python manage.py runserver {port}"

            elif project_type == 'flask':
                return f"python app.py"

            else:
                if os.path.exists(os.path.join(project_path, 'package.json')):
                    return f"npm start -- --port {port}"
                elif os.path.exists(os.path.join(project_path, 'Gemfile')):
                    return f"bundle exec rails server -p {port}"
                elif os.path.exists(os.path.join(project_path, 'manage.py')):
                    return f"python manage.py runserver {port}"
                else:
                    return None

        except Exception:
            return None

    def _store_process_info_db(self, project_id: int, user_id: int, pid: int, port: int,
                              project_path: str, command: str):
        """Store process information in database"""
        try:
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

            insert_query = """
            INSERT INTO project_processes
            (project_id, user_id, pid, port, project_path, start_command, start_time, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, NOW(), TRUE)
            """
            self.db.execute_query(insert_query,
                                (project_id, user_id, pid, port, project_path, command))

        except Exception:
            pass

    def _add_to_gemfile(self, project_path: str, gem_name: str):
        """Add gem to Gemfile in Rails project"""
        gemfile_path = os.path.join(project_path, 'Gemfile')

        try:
            gem_exists = False
            if os.path.exists(gemfile_path):
                with open(gemfile_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    if f"gem '{gem_name}'" in content or f'gem "{gem_name}"' in content:
                        gem_exists = True

            if not gem_exists:
                if os.path.exists(gemfile_path):
                    with open(gemfile_path, 'a', encoding='utf-8') as f:
                        f.write(f"\ngem '{gem_name}'")
                else:
                    with open(gemfile_path, 'w', encoding='utf-8') as f:
                        f.write(f"source 'https://rubygems.org'\n\ngem '{gem_name}'\n")
        except Exception:
            pass

    def sanitize_yaml_response(self, yaml_str: str) -> str:
        """
        Safely cleans YAML for parsing while preserving code syntax
        """
        lines = yaml_str.splitlines()
        cleaned_lines = []
        inside_block = False

        for line in lines:
            stripped = line.strip()

            if re.match(r'.*:\s*\|', line):
                inside_block = True
                cleaned_lines.append(line)
                continue

            if inside_block:
                if not line.startswith(' '):
                    inside_block = False
                cleaned_lines.append(line)
                continue

            # Quote npm package names starting with @
            line = re.sub(r'(^\s*-\s*)(@[\w/.-]+)', r'\1"\2"', line)
            line = re.sub(r'(^\s*)(@[\w/.-]+)(:)', r'\1"\2"\3', line)

            # Quote URLs
            line = re.sub(r'(^\s*-\s*)(https?://[^\s]+)', r'\1"\2"', line)
            line = re.sub(r'(:\s*)(https?://[^\s]+)', r'\1"\2"', line)

            cleaned_lines.append(line)

        yaml_str = "\n".join(cleaned_lines)
        return yaml_str.replace('\r\n', '\n')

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

    def _select_relevant_project(self, user_projects: list, query: str, user_id: int) -> str:
        """Select the most relevant project based on query context"""
        query_lower = query.lower()

        if any(keyword in query_lower for keyword in ['api', 'backend', 'server']):
            api_projects = [p for p in user_projects if 'api' in p.lower()]
            if api_projects:
                return api_projects[0]

        if any(keyword in query_lower for keyword in ['app', 'frontend', 'ui', 'component']):
            app_projects = [p for p in user_projects if 'app' in p.lower()]
            if app_projects:
                return app_projects[0]

        return user_projects[0] if user_projects else None

    def get_conversation_history(self, user_id: int, session_id: str, limit: int = 10) -> List[Dict]:
        """Get conversation history for a session"""
        return self.db.get_conversation_history(user_id, session_id, limit)

    def search_in_user_projects(self, user_id: int, query: str) -> List[Dict]:
        """Search for content in user's Redis-stored projects"""
        return self.redis_manager.search_in_user_projects(user_id, query)

    def get_all_conversations(self, user_id: int, limit: int = 50) -> List[Dict]:
        """Get all conversations across all sessions"""
        return self.db.get_all_conversations(user_id, limit)

    # ... (keep your other existing methods like process_with_anthropic, etc.)