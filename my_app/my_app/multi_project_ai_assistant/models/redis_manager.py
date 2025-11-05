import os
import redis
import json
import hashlib
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime
import fnmatch
import re
import time
from config import Config

class MultiProjectRedisManager:
    def __init__(self, redis_config: Dict):
        try:
            self.redis_client = redis.Redis(
                host=redis_config['host'],
                port=redis_config['port'],
                db=redis_config['db'],
                decode_responses=True,
                socket_connect_timeout=5
            )
            self.redis_client.ping()
            print("✅ Redis connection successful")
        except Exception as e:
            print(f"❌ Redis connection failed: {e}")
            self.redis_client = None

        self.project_key_prefix = "multi_project:"
        self.user_key_prefix = "user:"

    def index_project(self, project_path: str, user_id: int, project_id: str) -> Dict:
        """Index a project once and store in Redis"""
        print(f"🔍 Indexing project: {project_path} for user {user_id}")

        if not os.path.exists(project_path):
            raise ValueError(f"Project path does not exist: {project_path}")

        # Check if project is already indexed
        existing_index = self.get_project_index(user_id, project_id)
        if existing_index:
            print(f"✅ Project already indexed, using existing index")
            return existing_index

        stats = {
            'total_files': 0,
            'scanned_files': 0,
            'skipped_files': 0,
            'total_size': 0
        }

        project_files = []
        project_path_obj = Path(project_path)

        for root, dirs, files in os.walk(project_path):
            # Skip common directories
            if any(ignored in root for ignored in ['node_modules', '.git', 'build', 'dist', '.next', 'tmp', 'log', 'vendor/bundle']):
                continue

            for file in files:
                file_path = os.path.join(root, file)
                stats['total_files'] += 1

                try:
                    file_size = os.path.getsize(file_path)
                    stats['total_size'] += file_size

                    if file_size > 5000000:  # 5MB limit
                        stats['skipped_files'] += 1
                        continue

                    content = self.read_file_content(file_path)
                    relative_path = str(Path(file_path).relative_to(project_path_obj))

                    file_data = {
                        'path': relative_path,
                        'full_path': file_path,
                        'size': file_size,
                        'content': content,
                        'hash': hashlib.md5(content.encode()).hexdigest(),
                        'file_type': Path(file_path).suffix.lower(),
                        'last_indexed': datetime.now().isoformat()
                    }

                    # Store file in Redis with user/project association
                    file_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:file:{relative_path}"
                    self.redis_client.set(file_key, json.dumps(file_data))

                    project_files.append(file_data)
                    stats['scanned_files'] += 1

                    if stats['scanned_files'] % 50 == 0:
                        print(f"📁 Indexed {stats['scanned_files']} files...")

                except Exception as e:
                    stats['skipped_files'] += 1
                    print(f"❌ Error indexing {file_path}: {str(e)}")
                    continue

        # Store project metadata
        project_metadata = {
            'project_id': project_id,
            'user_id': user_id,
            'project_path': project_path,
            'project_type': self._detect_project_type(Path(project_path)),
            'total_files': stats['scanned_files'],
            'indexed_at': datetime.now().isoformat(),
            'files': [f['path'] for f in project_files]
        }

        # Store project metadata
        metadata_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:metadata"
        self.redis_client.set(metadata_key, json.dumps(project_metadata))

        # Add to user's projects list
        user_projects_key = f"{self.user_key_prefix}{user_id}:projects"
        self.redis_client.sadd(user_projects_key, project_id)

        print(f"✅ Project indexed successfully: {stats['scanned_files']} files")
        return project_metadata

    def get_project_index(self, user_id: int, project_id: str) -> Optional[Dict]:
        """Get project index from Redis without re-scanning"""
        metadata_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:metadata"
        metadata = self.redis_client.get(metadata_key)

        if metadata:
            return json.loads(metadata)
        return None

    def get_project_files(self, user_id: int, project_id: str) -> List[Dict]:
        """Get all files for a user's project from Redis (no re-scanning)"""
        if not self.redis_client:
            return []

        # Get project metadata first
        metadata = self.get_project_index(user_id, project_id)
        if not metadata:
            print(f"❌ Project {project_id} not indexed for user {user_id}")
            return []

        # Get all files from Redis using SCAN for better performance with large datasets
        pattern = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:file:*"
        file_keys = []
        cursor = 0

        while True:
            cursor, keys = self.redis_client.scan(cursor=cursor, match=pattern, count=100)
            file_keys.extend(keys)
            if cursor == 0:
                break

        files = []
        for file_key in file_keys:
            file_data = self.redis_client.get(file_key)
            if file_data:
                files.append(json.loads(file_data))

        print(f"📁 Retrieved {len(files)} files from Redis for project {project_id}")
        return files

    def find_component_file(self, component_name: str, user_id: int, project_id: str) -> Optional[Dict]:
        """Find component file by exact filename (case-insensitive) restricted to .ts, .tsx, .js"""
        print(f"🔍 Searching for component '{component_name}' (filename-only) in project {project_id}")

        project_files = self.get_project_files(user_id, project_id)
        if not project_files:
            print(f"❌ No files found for project {project_id}")
            return None

        allowed_exts = {'.ts', '.tsx', '.js'}
        target = component_name.lower()

        for file_data in project_files:
            file_path = file_data.get('path', '')
            ext = Path(file_path).suffix.lower()
            if ext not in allowed_exts:
                continue

            filename = os.path.basename(file_path)
            basename = os.path.splitext(filename)[0].lower()

            # Exact basename match (case-insensitive)
            if basename == target:
                print(f"✅ Found component '{component_name}' by filename: {file_path}")
                return {
                    'file_path': file_data.get('path'),
                    'full_path': file_data.get('full_path'),
                    'content': file_data.get('content')
                }

        print(f"❌ Component '{component_name}' not found by filename in .ts/.tsx/.js files")
        return None


    def get_user_projects(self, user_id: int) -> List[str]:
        """Get all project IDs for a user from Redis"""
        if not self.redis_client:
            return []

        user_projects_key = f"{self.user_key_prefix}{user_id}:projects"
        return list(self.redis_client.smembers(user_projects_key))

    def store_project_structure(self, project_paths: List[str], project_id: str = "default", user_id: int = None):
        """Store multiple project structures in Redis (index them first)"""
        if not self.redis_client:
            print("❌ Redis not available, skipping project storage")
            return {}

        all_project_data = {}

        for i, project_path in enumerate(project_paths):
            print(f"🔍 Indexing project {i+1}/{len(project_paths)}: {project_path}")

            # Index the project (this will only index if not already indexed)
            project_metadata = self.index_project(project_path, user_id, f"{project_id}_project_{i}")

            if project_metadata:
                all_project_data[f'project_{i}'] = project_metadata

        # Store main structure reference
        main_structure_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:main_structure"
        main_structure_data = {
            'project_paths': project_paths,
            'projects': all_project_data,
            'user_id': user_id,
            'total_projects': len(project_paths),
            'created_at': datetime.now().isoformat(),
            'project_id': project_id
        }
        self.redis_client.set(main_structure_key, json.dumps(main_structure_data))

        print(f"✅ All projects indexed and stored for user {user_id}")
        return all_project_data

    def get_project_structure(self, project_id: str = "default", user_id: int = None) -> Optional[Dict]:
        """Get main project structure from Redis"""
        if not self.redis_client:
            return None

        if user_id:
            main_structure_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:main_structure"
        else:
            main_structure_key = f"{self.project_key_prefix}{project_id}:main_structure"

        structure_data = self.redis_client.get(main_structure_key)
        if structure_data:
            return json.loads(structure_data)
        return None

    def find_reference_component_paths(self, reference_components: Dict[str, Dict], user_id: int, project_id: str) -> Dict[str, str]:
        """
        Find full paths (.ts, .tsx, .js) for given reference component names from Redis-indexed files.
        This uses filename-only matching (no content search).
        """
        print("🔍 Resolving reference component file paths (filename-only) from Redis...")

        if not reference_components:
            print("⚠️ No reference components provided.")
            return {}

        reference_paths = {}

        for component_name in reference_components.keys():
            print(f"🔎 Looking for component file named: {component_name}")
            result = self.find_component_file(component_name, user_id, project_id)
            if result and result.get("full_path"):
                reference_paths[component_name] = result["full_path"]
                print(f"✅ Found: {component_name} → {result['full_path']}")
            else:
                print(f"⚠️ Not found by filename in Redis: {component_name}")

        print(f"📦 Total reference files found: {len(reference_paths)}")
        return reference_paths



    def get_reference_components(self, reference_paths: List[str], user_id: int, project_id: str) -> Dict[str, str]:
        """Get content of reference components from indexed project"""
        reference_components = {}

        if not reference_paths:
            return reference_components

        project_files = self.get_project_files(user_id, project_id)

        for ref_path in reference_paths:
            for file_data in project_files:
                file_path = file_data.get('path', '')
                # More flexible matching for reference paths
                if (ref_path in file_path or
                    os.path.basename(ref_path) in file_path or
                    any(part in file_path for part in ref_path.split('/'))):

                    content = file_data.get('content', '')
                    if content and content not in ["[Binary file - content not readable]", "[Error reading file:"]:
                        reference_components[file_path] = content
                    break

        print(f"📚 Found {len(reference_components)} reference components")
        return reference_components

    def read_file_content(self, file_path: str) -> str:
        """Read file content with proper error handling"""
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

    def _detect_project_type(self, project_path: Path) -> str:
        """Detect project type based on directory structure and files"""
        if (project_path / 'package.json').exists():
            # Check for specific frameworks
            package_json_path = project_path / 'package.json'
            try:
                with open(package_json_path, 'r') as f:
                    package_data = json.load(f)
                    dependencies = package_data.get('dependencies', {})
                    dev_dependencies = package_data.get('devDependencies', {})

                    if 'next' in dependencies or 'next' in dev_dependencies:
                        return 'nextjs'
                    elif 'vue' in dependencies or 'vue' in dev_dependencies:
                        return 'vue'
                    elif 'svelte' in dependencies or 'svelte' in dev_dependencies:
                        return 'svelte'
                    elif 'react' in dependencies or 'react' in dev_dependencies:
                        return 'react'
                    elif 'angular' in dependencies or 'angular' in dev_dependencies:
                        return 'angular'
            except:
                pass
            return 'node'
        elif (project_path / 'Gemfile').exists():
            return 'rails'
        elif (project_path / 'app').exists() and (project_path / 'config').exists():
            return 'rails'
        elif (project_path / 'src').exists():
            return 'react'  # default assumption
        elif (project_path / 'pom.xml').exists():
            return 'java'
        elif (project_path / 'requirements.txt').exists():
            return 'python'
        return 'unknown'

    def is_project_indexed(self, user_id: int, project_id: str) -> bool:
        """Check if project is already indexed in Redis"""
        metadata_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:metadata"
        return self.redis_client.exists(metadata_key) > 0

    def get_indexing_status(self, user_id: int, project_id: str) -> Dict:
        """Get indexing status for a project"""
        metadata_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:metadata"
        metadata = self.redis_client.get(metadata_key)

        if metadata:
            metadata_dict = json.loads(metadata)
            return {
                'indexed': True,
                'total_files': metadata_dict.get('total_files', 0),
                'indexed_at': metadata_dict.get('indexed_at'),
                'project_type': metadata_dict.get('project_type', 'unknown')
            }
        else:
            return {'indexed': False}

    def delete_user_project(self, user_id: int, project_id: str):
        """Delete all project data for a specific user and project"""
        if not self.redis_client:
            return False

        try:
            # Get all keys for this user and project using SCAN for safety
            pattern = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:*"
            keys = []
            cursor = 0

            while True:
                cursor, found_keys = self.redis_client.scan(cursor=cursor, match=pattern, count=100)
                keys.extend(found_keys)
                if cursor == 0:
                    break

            if keys:
                self.redis_client.delete(*keys)
                print(f"✅ Deleted {len(keys)} Redis keys for user {user_id}, project {project_id}")

            # Remove from user's project list
            user_projects_key = f"{self.user_key_prefix}{user_id}:projects"
            self.redis_client.srem(user_projects_key, project_id)

            return True
        except Exception as e:
            print(f"❌ Error deleting project from Redis: {e}")
            return False

    def sync_with_existing_data(self, user_id: int, project_id: str) -> bool:
        """Sync with data that might have been added by the sync script"""
        if not self.redis_client:
            return False

        # Check if project exists with the new structure
        metadata_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:metadata"
        if self.redis_client.exists(metadata_key):
            print(f"✅ Project {project_id} already exists with new structure")
            return True

        # Check if project exists with old structure (for migration)
        old_key = f"project:{user_id}:{project_id}"
        if self.redis_client.exists(old_key):
            print(f"🔄 Migrating project from old structure: {old_key}")
            return self._migrate_from_old_structure(user_id, project_id, old_key)

        return False

    def _migrate_from_old_structure(self, user_id: int, project_id: str, old_key: str) -> bool:
        """Migrate data from old Redis structure to new structure"""
        try:
            # Get all files from old hash structure
            old_files = self.redis_client.hgetall(old_key)
            project_files = []
            project_path = f"{Config.BASE_PROJECT_DIR}/{user_id}/{project_id}"

            for file_path, content in old_files.items():
                file_data = {
                    'path': file_path,
                    'full_path': os.path.join(project_path, file_path),
                    'size': len(content),
                    'content': content,
                    'hash': hashlib.md5(content.encode()).hexdigest(),
                    'file_type': Path(file_path).suffix.lower(),
                    'last_indexed': datetime.now().isoformat()
                }

                # Store with new key structure
                new_file_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:file:{file_path}"
                self.redis_client.set(new_file_key, json.dumps(file_data))
                project_files.append(file_data)

            # Create metadata
            project_metadata = {
                'project_id': project_id,
                'user_id': user_id,
                'project_path': project_path,
                'project_type': self._detect_project_type(Path(project_path)),
                'total_files': len(project_files),
                'indexed_at': datetime.now().isoformat(),
                'files': [f['path'] for f in project_files]
            }

            metadata_key = f"{self.project_key_prefix}user:{user_id}:project:{project_id}:metadata"
            self.redis_client.set(metadata_key, json.dumps(project_metadata))

            # Add to user projects
            user_projects_key = f"{self.user_key_prefix}{user_id}:projects"
            self.redis_client.sadd(user_projects_key, project_id)

            print(f"✅ Migrated {len(project_files)} files from old structure")
            return True

        except Exception as e:
            print(f"❌ Error migrating from old structure: {e}")
            return False