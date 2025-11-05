import os
import redis
from pathlib import Path
import ollama
import hashlib
from typing import List, Dict, Optional
import time
import re
import json

class RedisFileScanner:
    def __init__(self, redis_host='localhost', redis_port=6379, redis_db=0, redis_password=None):
        self.redis_client = redis.Redis(
            host=redis_host,
            port=redis_port,
            db=redis_db,
            password=redis_password,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5
        )
        try:
            self.redis_client.ping()
            print("✅ Successfully connected to Redis")
        except redis.ConnectionError:
            print("❌ Could not connect to Redis. Please make sure Redis server is running.")
            raise

    def get_file_hash(self, file_path: str) -> str:
        """Generate hash for file to detect changes"""
        try:
            stat = os.stat(file_path)
            return hashlib.md5(f"{file_path}{stat.st_mtime}{stat.st_size}".encode()).hexdigest()
        except:
            return hashlib.md5(file_path.encode()).hexdigest()

    def scan_directory(self, directory_path: str, max_file_size: int = 5000000) -> Dict:
        """Scan directory and store file information in Redis"""
        if not os.path.exists(directory_path):
            raise ValueError(f"Directory does not exist: {directory_path}")

        stats = {
            'total_files': 0,
            'scanned_files': 0,
            'skipped_files': 0,
            'total_size': 0
        }

        pipeline = self.redis_client.pipeline()

        for root, dirs, files in os.walk(directory_path):
            for file in files:
                file_path = os.path.join(root, file)
                stats['total_files'] += 1

                try:
                    file_size = os.path.getsize(file_path)
                    stats['total_size'] += file_size

                    if file_size > max_file_size:
                        stats['skipped_files'] += 1
                        continue

                    file_hash = self.get_file_hash(file_path)
                    file_type = Path(file_path).suffix.lower()

                    existing_hash = self.redis_client.hget(f"file:{file_path}", "hash")

                    if existing_hash == file_hash:
                        stats['skipped_files'] += 1
                        continue

                    content = self.read_file_content(file_path)

                    file_data = {
                        'file_path': file_path,
                        'file_name': file,
                        'file_size': str(file_size),
                        'file_type': file_type,
                        'file_hash': file_hash,
                        'content': content,
                        'content_length': str(len(content)),
                        'last_scan': str(time.time())
                    }

                    pipeline.hset(f"file:{file_path}", mapping=file_data)
                    pipeline.sadd("file_index", file_path)

                    if file_type:
                        pipeline.sadd(f"file_type:{file_type}", file_path)

                    stats['scanned_files'] += 1

                    if stats['scanned_files'] % 50 == 0:
                        pipeline.execute()
                        print(f"📁 Processed {stats['scanned_files']} files...")

                except Exception as e:
                    stats['skipped_files'] += 1
                    print(f"❌ Error processing {file_path}: {str(e)}")
                    continue

        pipeline.execute()
        self.redis_client.hset("scan_stats", mapping=stats)

        print(f"\n📊 Scan completed!")
        print(f"✅ Total files found: {stats['total_files']}")
        print(f"✅ Files scanned: {stats['scanned_files']}")
        print(f"❌ Files skipped: {stats['skipped_files']}")
        print(f"💾 Total size: {stats['total_size'] / (1024*1024):.2f} MB")

        return stats

    def read_file_content(self, file_path: str) -> str:
        """Read file content with proper error handling and encoding detection"""
        binary_extensions = {'.pyc', '.so', '.dll', '.exe', '.bin', '.jpg', '.png', '.gif',
                           '.pdf', '.zip', '.tar', '.gz', '.ico', '.woff', '.ttf', '.otf'}

        file_ext = Path(file_path).suffix.lower()
        if file_ext in binary_extensions:
            return "[Binary file - content not readable]"

        encodings = ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1', 'utf-16']

        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as file:
                    content = file.read()
                    if any(char in content for char in ['\0', '\x01', '\x02']):
                        return "[Binary file - content not readable]"
                    return content
            except UnicodeDecodeError:
                continue
            except Exception as e:
                return f"[Error reading file: {str(e)}]"

        return "[Binary file - content not readable]"

    def get_file_content(self, file_path: str) -> Optional[str]:
        """Retrieve file content from Redis"""
        try:
            content = self.redis_client.hget(f"file:{file_path}", "content")
            return content
        except Exception as e:
            print(f"Error retrieving file content: {e}")
            return None

    def get_file_by_path(self, file_path: str) -> Optional[Dict]:
        """Get specific file by path"""
        try:
            file_data = self.redis_client.hgetall(f"file:{file_path}")
            return file_data if file_data else None
        except:
            return None

    def get_all_files(self) -> List[Dict]:
        """Get all files from Redis"""
        files = []
        all_file_paths = self.redis_client.smembers("file_index")

        for file_path in all_file_paths:
            file_data = self.redis_client.hgetall(f"file:{file_path}")
            files.append(file_data)

        return files

class OllamaQueryHandler:
    def __init__(self, model_name: str = "qwen3-coder:480b-cloud"):
        self.model_name = model_name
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

    def modify_component_based_on_requirement(self, requirement_data: dict, file_scanner: RedisFileScanner) -> str:
        """Modify components based on the requirement JSON format"""
        try:
            # Parse the requirement data
            if isinstance(requirement_data, str):
                requirement_data = json.loads(requirement_data)

            feature_request = requirement_data.get('feature_request', '')
            requirements = requirement_data.get('requirements', [])
            reference_components = requirement_data.get('referenceComponents', {})

            print(f"🎯 Processing feature request: {feature_request}")

            results = []

            for req in requirements:
                component_name = req.get('component')
                requirement_text = req.get('requirement', '')
                is_new_component = req.get('isNewComponent', False)
                component_type = req.get('componentType', 'component')

                print(f"🔧 Processing {component_name}: {requirement_text}")

                # Get reference component code if available
                reference_code = ""
                if component_name in reference_components:
                    reference_code = reference_components[component_name].get('appCode', '')

                # Find the actual file in the scanned directory
                component_file = self.find_component_file(component_name, file_scanner)

                if component_file:
                    # Modify existing component
                    result = self.modify_existing_component(
                        component_file,
                        requirement_text,
                        reference_code,
                        file_scanner
                    )
                    results.append({
                        'component': component_name,
                        'file_path': component_file['file_path'],
                        'result': result
                    })
                else:
                    # Create new component
                    if is_new_component:
                        result = self.create_new_component(
                            component_name,
                            requirement_text,
                            reference_code,
                            file_scanner
                        )
                        results.append({
                            'component': component_name,
                            'file_path': f"New component: {component_name}",
                            'result': result
                        })
                    else:
                        results.append({
                            'component': component_name,
                            'file_path': 'Not found',
                            'result': f"❌ Component {component_name} not found and is not marked as new"
                        })

            # Format the final output
            output = f"FEATURE REQUEST: {feature_request}\n\n"
            output += "MODIFICATION RESULTS:\n" + "="*50 + "\n"

            for result in results:
                output += f"\n📄 COMPONENT: {result['component']}\n"
                output += f"📁 FILE: {result['file_path']}\n"
                output += f"📝 RESULT:\n{result['result']}\n"
                output += "-" * 50 + "\n"

            return output

        except Exception as e:
            return f"❌ Error processing requirement: {str(e)}"

    def find_component_file(self, component_name: str, file_scanner: RedisFileScanner) -> Optional[Dict]:
        """Find component file by name"""
        all_files = file_scanner.get_all_files()

        # Look for files that might contain this component
        possible_patterns = [
            f"*{component_name}*",
            f"*{component_name.lower()}*",
            f"*{component_name}*.js",
            f"*{component_name}*.jsx",
            f"*{component_name}*.ts",
            f"*{component_name}*.tsx"
        ]

        for file_data in all_files:
            file_path = file_data.get('file_path', '').lower()
            file_content = file_data.get('content', '').lower()

            # Check if component name appears in file path or content
            if (component_name.lower() in file_path or
                f"class {component_name}" in file_content or
                f"function {component_name}" in file_content or
                f"const {component_name}" in file_content):
                return file_data

        return None

    def modify_existing_component(self, component_file: Dict, requirement: str, reference_code: str, file_scanner: RedisFileScanner) -> str:
        """Modify an existing component based on requirements"""
        file_path = component_file['file_path']
        current_content = component_file['content']

        if not current_content or current_content in ["[Binary file - content not readable]", "[Error reading file:"]:
            return f"❌ Cannot read file content: {file_path}"

        # Prepare the modification prompt
        prompt = f"""MODIFY COMPONENT REQUEST:

FILE: {file_path}
REQUIREMENT: {requirement}

CURRENT FILE CONTENT:
{current_content}

{f"REFERENCE CODE (for guidance):\n{reference_code}" if reference_code else ""}

INSTRUCTIONS:
1. Analyze the current component code
2. Implement the required changes exactly as specified in the requirement
3. Return ONLY the complete modified code for the entire file
4. Ensure the code is functional and follows React best practices
5. Do not include any explanations, comments about changes, or markdown formatting
6. Return the exact code that should replace the current file content

MODIFIED CODE:"""

        try:
            print(f"🤖 Generating modification for {file_path}...")

            response = ollama.chat(
                model=self.model_name,
                messages=[{'role': 'user', 'content': prompt}]
            )

            modified_content = response['message']['content']

            # Clean up the response to remove any explanatory text
            # Extract just the code if there's any explanatory text
            lines = modified_content.split('\n')
            code_lines = []
            in_code = False

            for line in lines:
                if line.strip().startswith('```'):
                    in_code = not in_code
                    continue
                if in_code or not any(keyword in line.lower() for keyword in ['here is', 'modified code', 'changes:', 'explanation']):
                    code_lines.append(line)

            cleaned_content = '\n'.join(code_lines).strip()

            return f"✅ MODIFICATION SUCCESSFUL\n\nMODIFIED CODE:\n{cleaned_content}"

        except Exception as e:
            return f"❌ Error generating modification: {str(e)}"

    def create_new_component(self, component_name: str, requirement: str, reference_code: str, file_scanner: RedisFileScanner) -> str:
        """Create a new component based on requirements"""
        prompt = f"""CREATE NEW COMPONENT REQUEST:

COMPONENT NAME: {component_name}
REQUIREMENT: {requirement}

{f"REFERENCE CODE (for guidance):\n{reference_code}" if reference_code else ""}

INSTRUCTIONS:
1. Create a complete React component based on the requirement
2. Use the component name specified
3. Ensure the code is functional and follows React best practices
4. Return ONLY the complete component code
5. Do not include any explanations or markdown formatting
6. Return the exact code that should be saved in a new file

COMPONENT CODE:"""

        try:
            print(f"🤖 Creating new component: {component_name}...")

            response = ollama.chat(
                model=self.model_name,
                messages=[{'role': 'user', 'content': prompt}]
            )

            component_code = response['message']['content']

            # Clean up the response
            lines = component_code.split('\n')
            code_lines = []
            in_code = False

            for line in lines:
                if line.strip().startswith('```'):
                    in_code = not in_code
                    continue
                if in_code or not any(keyword in line.lower() for keyword in ['here is', 'new component', 'created component', 'explanation']):
                    code_lines.append(line)

            cleaned_content = '\n'.join(code_lines).strip()

            return f"✅ NEW COMPONENT CREATED\n\nCOMPONENT CODE:\n{cleaned_content}"

        except Exception as e:
            return f"❌ Error creating component: {str(e)}"

def main():
    # Configuration
    SCAN_DIRECTORY = "/Users/shivareddy/embed-aplication/oct-oct-22-model-configuration-upload-projects-git-working/my-blue-app"
    OLLAMA_MODEL = "qwen3-coder:480b-cloud"

    print("🚀 Initializing Component Modifier with Ollama...")
    print(f"📁 Scan Directory: {SCAN_DIRECTORY}")
    print(f"🤖 Ollama Model: {OLLAMA_MODEL}")

    # Test Ollama connection
    try:
        print("🔍 Testing Ollama connection...")
        ollama.list()
        print("✅ Ollama connection successful!")
    except Exception as e:
        print(f"❌ Ollama connection failed: {e}")
        print("💡 Please make sure Ollama is running: ollama serve")
        return

    # Initialize Redis scanner
    try:
        scanner = RedisFileScanner()
    except Exception as e:
        print("❌ Failed to initialize Redis scanner. Exiting.")
        return

    # Initialize Ollama handler
    ollama_handler = OllamaQueryHandler(OLLAMA_MODEL)

    if not ollama_handler.model_name:
        print("❌ No Ollama model available. Exiting.")
        return

    # Auto-scan on startup
    print("\n🔍 Scanning directory for components...")
    try:
        scanner.scan_directory(SCAN_DIRECTORY)
        print("✅ Directory scan completed!")
    except Exception as e:
        print(f"❌ Initial scan failed: {e}")

    while True:
        print("\n" + "="*60)
        print("🎯 COMPONENT MODIFIER - DIRECT REQUIREMENT PROCESSOR")
        print("="*60)
        print("1. Process requirement JSON")
        print("2. Rescan directory")
        print("0. Exit")
        print("\n📝 Enter your requirement in JSON format like:")
        print("""
{
    "feature_request": "Add middle name field to contact us form",
    "requirements": [
        {
            "component": "ContactForm",
            "requirement": "Add middle name field to contact us form",
            "isNewComponent": false
        }
    ],
    "referenceComponents": {
        "ContactForm": {
            "appCode": "current component code..."
        }
    }
}""")

        choice = input("\n🎯 Enter your choice (0-2): ").strip()

        if choice == '1':
            print("\n📥 Paste your requirement JSON (press Ctrl+D when done):")

            # Read multi-line JSON input
            lines = []
            try:
                while True:
                    line = input()
                    lines.append(line)
            except EOFError:
                pass

            json_input = '\n'.join(lines)

            if json_input.strip():
                try:
                    # Process the requirement
                    result = ollama_handler.modify_component_based_on_requirement(json_input, scanner)
                    print(f"\n🎉 PROCESSING COMPLETE!\n{'='*60}")
                    print(result)
                    print("="*60)

                    # Ask if user wants to save the changes
                    save_choice = input("\n💾 Do you want to save these changes to files? (y/n): ").strip().lower()
                    if save_choice == 'y':
                        print("💡 Saving functionality can be implemented here")

                except Exception as e:
                    print(f"❌ Error processing requirement: {e}")
            else:
                print("❌ No JSON input provided.")

        elif choice == '2':
            print(f"📁 Rescanning directory: {SCAN_DIRECTORY}")
            try:
                scanner.scan_directory(SCAN_DIRECTORY)
                print("✅ Rescan completed!")
            except Exception as e:
                print(f"❌ Rescan failed: {e}")

        elif choice == '0':
            print("👋 Goodbye!")
            break

        else:
            print("❌ Invalid choice! Please enter 0-2.")

if __name__ == "__main__":
    main()