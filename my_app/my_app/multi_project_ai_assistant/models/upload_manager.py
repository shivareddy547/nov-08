import threading
import time
import os
import shutil
import re
import subprocess
from datetime import datetime
import json
import requests
import zipfile
import io
from config import Config

class UploadManager:
    def __init__(self, webui):
        self.webui = webui
        self.upload_tasks = {}

    # ----------------------- Redis & Progress Methods -----------------------
    def _get_redis_client(self):
        """Get Redis client from assistant or create direct connection"""
        try:
            if hasattr(self.webui, 'get_user_assistant') and callable(self.webui.get_user_assistant):
                assistant = self.webui.get_user_assistant(1, [])
                if assistant and hasattr(assistant, 'redis_manager') and assistant.redis_manager and hasattr(assistant.redis_manager, 'redis_client'):
                    print("✅ Using Redis client from assistant.redis_manager")
                    return assistant.redis_manager.redis_client

            # Fallback: direct connection
            print("⚠️ No Redis client found via assistant, trying direct connection...")
            try:
                import redis
                redis_client = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True, socket_connect_timeout=5)
                redis_client.ping()
                print("✅ Direct Redis connection successful")
                return redis_client
            except Exception as e:
                print(f"❌ Direct Redis connection failed: {e}")
                return None
        except Exception as e:
            print(f"❌ Error getting Redis client: {e}")
            return None

    def _update_git_progress(self, user_id, redis_project_id, progress):
        """Update Git-specific progress in Redis"""
        try:
            redis_client = self._get_redis_client()
            if redis_client:
                progress_key = f"git_progress:user:{user_id}:project:{redis_project_id}"
                progress.setdefault('percentage', 0)
                progress.setdefault('status', 'unknown')
                progress.setdefault('message', 'Processing...')
                progress.setdefault('terminal_output', [])
                redis_client.setex(progress_key, 900, json.dumps(progress))
                print(f"📊 Progress stored: {progress['status']} - {progress['percentage']}%")
            else:
                if not hasattr(self, 'progress_store'):
                    self.progress_store = {}
                progress_key = f"git_progress:user:{user_id}:project:{redis_project_id}"
                self.progress_store[progress_key] = progress
                print(f"⚠️ Using in-memory storage: {progress['status']} - {progress['percentage']}%")
        except Exception as e:
            print(f"❌ Error updating Git progress: {e}")

    def get_git_progress(self, user_id, redis_project_id):
        """Get Git-specific progress from Redis or memory"""
        try:
            if hasattr(self, 'progress_store'):
                progress_key = f"git_progress:user:{user_id}:project:{redis_project_id}"
                if progress_key in self.progress_store:
                    progress = self.progress_store[progress_key]
                    print(f"📊 Progress from memory: {progress.get('status', 'unknown')} - {progress.get('percentage', 0)}%")
                    return progress

            redis_client = self._get_redis_client()
            if redis_client:
                progress_key = f"git_progress:user:{user_id}:project:{redis_project_id}"
                progress_data = redis_client.get(progress_key)
                if progress_data:
                    progress = json.loads(progress_data)
                    print(f"📊 Progress from Redis: {progress.get('status', 'unknown')} - {progress.get('percentage', 0)}%")
                    return progress
        except Exception as e:
            print(f"❌ Error getting Git progress: {e}")
        return {'status': 'unknown', 'percentage': 0, 'message': 'No progress data available', 'terminal_output': ['Waiting for progress updates...']}

    def _add_terminal_output(self, user_id, redis_project_id, message):
        """Add message to terminal output with timestamp"""
        try:
            timestamp = datetime.now().strftime("%H:%M:%S")
            terminal_line = f"[{timestamp}] {message}"
            print(f"📝 TERMINAL: {terminal_line}")
            current_progress = self.get_git_progress(user_id, redis_project_id).copy()
            terminal_output = current_progress.get('terminal_output', [])
            terminal_output.append(terminal_line)
            if len(terminal_output) > 20:
                terminal_output = terminal_output[-20:]
            current_progress['terminal_output'] = terminal_output
            current_progress.setdefault('percentage', 0)
            current_progress.setdefault('status', 'processing')
            current_progress.setdefault('message', 'Processing...')
            self._update_git_progress(user_id, redis_project_id, current_progress)
        except Exception as e:
            print(f"❌ Error adding terminal output: {e}")

    # ----------------------- Upload / Sync Methods -----------------------
    def sync_uploaded_files(self, uploaded_dir, project_dir, project_type):
        """
        Sync uploaded files into an existing project.
        If project_type == 'react', replace/add specific files to correct subdirectories.
        """
        try:
            print(f"🔄 Syncing uploaded files to {project_dir} for type: {project_type}")

            if not os.path.exists(uploaded_dir):
                print(f"❌ Uploaded directory not found: {uploaded_dir}")
                return False

            if not os.path.exists(project_dir):
                print(f"⚠️ Project directory not found. Creating new one at {project_dir}")
                os.makedirs(project_dir, exist_ok=True)

            # Only sync specific files for React projects
            if project_type == 'react':
                # Define source files and their specific destination paths
                print(555555555555555555555555555555)
                print(project_dir)
                react_files_mapping = {
                    os.path.join(Config.BASE_PROJECT_DIR, "dev-click-assistant.js"):
                        os.path.join(project_dir, "public", "dev-click-assistant.js"),
                    os.path.join(Config.BASE_PROJECT_DIR, "index.html"):
                        os.path.join(project_dir, "public", "index.html")
                }

                files_to_ignore = []
                for src_file, dest_file in react_files_mapping.items():
                    if os.path.exists(src_file):
                        # Ensure destination directory exists
                        dest_dir = os.path.dirname(dest_file)
                        os.makedirs(dest_dir, exist_ok=True)

                        # Remove existing file if it exists
                        if os.path.exists(dest_file):
                            os.remove(dest_file)
                            print(f"🗑️ Removed existing file: {dest_file}")

                        # Copy the new file
                        shutil.copy2(src_file, dest_file)
                        print(f"✅ Replaced/added React file: {os.path.basename(src_file)} -> {dest_file}")

                        # Add to ignore list for .gitignore
                        files_to_ignore.append(os.path.basename(src_file))
                    else:
                        print(f"⚠️ Source file not found, skipping: {src_file}")

                # Update .gitignore in public folder
                self._update_gitignore_in_public_folder(project_dir, files_to_ignore)
                return True

            # For other project types, do full directory sync
            ignore_dirs = {'.git', 'node_modules', '__pycache__'}
            for root, dirs, files in os.walk(uploaded_dir):
                dirs[:] = [d for d in dirs if d not in ignore_dirs]
                rel_path = os.path.relpath(root, uploaded_dir)
                target_dir = os.path.join(project_dir, rel_path)
                os.makedirs(target_dir, exist_ok=True)
                for file in files:
                    src_file = os.path.join(root, file)
                    dest_file = os.path.join(target_dir, file)
                    shutil.copy2(src_file, dest_file)
                    print(f"✅ Synced: {rel_path}/{file}")

            print("🎉 Upload sync complete!")
            return True
        except Exception as e:
            print(f"❌ Error syncing uploaded files: {e}")
            return False

    def _update_gitignore_in_public_folder(self, project_dir, files_to_ignore):
        """Update .gitignore file in public folder to ignore specific files"""
        try:
            public_gitignore_path = os.path.join(project_dir, "public", ".gitignore")

            # Create public directory if it doesn't exist
            public_dir = os.path.join(project_dir, "public")
            os.makedirs(public_dir, exist_ok=True)

            # Read existing .gitignore content if it exists
            existing_ignores = set()
            if os.path.exists(public_gitignore_path):
                with open(public_gitignore_path, 'r') as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith('#'):
                            existing_ignores.add(line)
                print(f"📖 Found existing .gitignore with {len(existing_ignores)} entries")

            # Add new files to ignore
            for file_to_ignore in files_to_ignore:
                existing_ignores.add(file_to_ignore)

            # Write updated .gitignore
            with open(public_gitignore_path, 'w') as f:
                f.write("# Auto-generated gitignore for uploaded files\n")
                for ignore_item in sorted(existing_ignores):
                    f.write(f"{ignore_item}\n")

            print(f"✅ Updated .gitignore in public folder: {public_gitignore_path}")
            print(f"📝 Files ignored: {', '.join(files_to_ignore)}")

        except Exception as e:
            print(f"❌ Error updating .gitignore in public folder: {e}")

    # ----------------------- Git Clone Methods -----------------------
    def start_git_clone_task(self, user_id, project_name, git_url, project_dir, redis_project_id, git_username='', git_token=''):
        """Start Git clone in background thread"""
        task_id = f"git_{user_id}_{redis_project_id}"
        progress = {
            'status': 'starting',
            'percentage': 5,
            'user_id': user_id,
            'project_id': redis_project_id,
            'message': f'Starting Git clone from {self._mask_git_url(git_url)}...',
            'terminal_output': [f'🚀 Starting Git clone from {self._mask_git_url(git_url)}...']
        }
        self._update_git_progress(user_id, redis_project_id, progress)
        self.upload_tasks[task_id] = {'thread': None, 'progress': progress}
        thread = threading.Thread(target=self._process_git_clone, args=(user_id, project_name, git_url, project_dir, redis_project_id, git_username, git_token))
        thread.daemon = True
        thread.start()
        self.upload_tasks[task_id]['thread'] = thread
        return task_id

    def _process_git_clone(self, user_id, project_name, git_url, project_dir, redis_project_id, git_username='', git_token=''):
        import traceback
        try:
            # Clean existing directory
            if os.path.exists(project_dir):
                shutil.rmtree(project_dir)
            os.makedirs(project_dir, exist_ok=True)

            # Try direct download if no auth
            if not git_username and not git_token:
                direct_success = self._download_public_repo(user_id, redis_project_id, git_url, project_dir)
                if direct_success:
                    self._add_terminal_output(user_id, redis_project_id, "✅ Successfully downloaded via direct method!")
                    self._update_git_progress(user_id, redis_project_id, {'status':'processing','percentage':80,'message':'📦 Processing downloaded files...'})
                    return self._analyze_and_save_project(user_id, project_name, git_url, project_dir, redis_project_id)

            # Git clone
            success = self._git_clone_with_progress(user_id, redis_project_id, git_url, project_dir, git_username, git_token)
            if not success:
                raise Exception("Git clone failed")
            return self._analyze_and_save_project(user_id, project_name, git_url, project_dir, redis_project_id)
        except Exception as e:
            self._add_terminal_output(user_id, redis_project_id, f"❌ Error: {str(e)}")
            if os.path.exists(project_dir):
                shutil.rmtree(project_dir)
            self._update_git_progress(user_id, redis_project_id, {'status':'error','percentage':100,'message':f'Download failed: {str(e)}'})

    def _git_clone_with_progress(self, user_id, redis_project_id, git_url, project_dir, git_username, git_token):
        """Clone Git repository"""
        try:
            clone_cmd = ['git', 'clone', '--depth', '1', git_url, project_dir]
            result = subprocess.run(clone_cmd, capture_output=True, text=True, timeout=300)
            if result.returncode != 0:
                self._add_terminal_output(user_id, redis_project_id, f"❌ Git error: {result.stderr.strip()}")
                return False
            self._add_terminal_output(user_id, redis_project_id, "✅ Repository cloned successfully!")
            return True
        except Exception as e:
            self._add_terminal_output(user_id, redis_project_id, f"❌ Clone error: {str(e)}")
            return False

    def _download_public_repo(self, user_id, redis_project_id, git_url, project_dir):
        """Download public repository as ZIP"""
        try:
            if 'github.com' in git_url:
                if git_url.endswith('.git'): git_url = git_url[:-4]
                parts = git_url.split('/')
                username, repo_name = parts[-2], parts[-1]
                zip_url = f"https://github.com/{username}/{repo_name}/archive/main.zip"
            elif 'gitlab.com' in git_url:
                if git_url.endswith('.git'): git_url = git_url[:-4]
                parts = git_url.split('/')
                username, repo_name = parts[-2], parts[-1]
                zip_url = f"https://gitlab.com/{username}/{repo_name}/-/archive/main/{repo_name}-main.zip"
            else:
                raise Exception("Only GitHub and GitLab supported")
            response = requests.get(zip_url, stream=True, timeout=30)
            response.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(response.content)) as zip_file:
                zip_file.extractall(project_dir)
            # Move files from subdir to main dir
            extracted_dirs = [d for d in os.listdir(project_dir) if os.path.isdir(os.path.join(project_dir, d))]
            if extracted_dirs:
                main_extracted_dir = os.path.join(project_dir, extracted_dirs[0])
                for item in os.listdir(main_extracted_dir):
                    shutil.move(os.path.join(main_extracted_dir, item), os.path.join(project_dir, item))
                shutil.rmtree(main_extracted_dir)
            self._add_terminal_output(user_id, redis_project_id, "✅ ZIP extracted successfully!")
            return True
        except Exception as e:
            self._add_terminal_output(user_id, redis_project_id, f"❌ Direct download failed: {str(e)}")
            return False

    # ----------------------- Project Analysis & Save -----------------------
    def _analyze_and_save_project(self, user_id, project_name, git_url, project_dir, redis_project_id):
        """Analyze project and sync React files if needed"""
        try:
            from models.database import PostgresDB
            db = PostgresDB(self.webui.db_config)
            project_type = self._detect_project_type(project_dir)
            file_count = self._count_files(project_dir)
            self._add_terminal_output(user_id, redis_project_id, f"📋 Detected project type: {project_type}")
            self._add_terminal_output(user_id, redis_project_id, f"📊 Found {file_count} files in project")

            # Save project in DB
            project_id = db.create_user_project(
                user_id=user_id,
                project_name=project_name,
                project_type=project_type,
                project_path=project_dir,
                redis_project_id=redis_project_id,
                git_url=git_url
            )

            if project_type == 'react':
                uploaded_dir = Config.BASE_PROJECT_DIR
                self.sync_uploaded_files(uploaded_dir, project_dir, project_type)

            self._update_git_progress(user_id, redis_project_id, {'status':'completed','percentage':100,'message':'🎉 Project ready','project_id':project_id})
            self._add_terminal_output(user_id, redis_project_id, f"🎉 Project setup completed successfully at {project_dir}")
            return True
        except Exception as e:
            self._add_terminal_output(user_id, redis_project_id, f"❌ Error in final setup: {str(e)}")
            raise

    # ----------------------- Utility Methods -----------------------
    def _detect_project_type(self, project_dir):
        if os.path.exists(os.path.join(project_dir, 'package.json')):
            return 'react'
        elif os.path.exists(os.path.join(project_dir, 'Gemfile')):
            return 'rails'
        elif os.path.exists(os.path.join(project_dir, 'requirements.txt')):
            return 'python'
        elif os.path.exists(os.path.join(project_dir, 'pom.xml')):
            return 'java'
        else:
            return 'generic'

    def _count_files(self, directory):
        count = 0
        for root, dirs, files in os.walk(directory):
            if 'node_modules' in root or '.git' in root:
                continue
            count += len(files)
        return count

    def _mask_git_url(self, git_url):
        if '@' in git_url:
            if '://' in git_url:
                return re.sub(r'://[^@]+@', '://***@', git_url)
        return git_url