import os
import time
import redis
import json
import hashlib
from datetime import datetime
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from config import Config
REDIS_HOST = "localhost"
REDIS_PORT = 6379
USER_PROJECTS_PATH = Config.BASE_PROJECT_DIR

r = redis.StrictRedis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

# Use the same key prefixes as MultiProjectRedisManager
PROJECT_KEY_PREFIX = "multi_project:"
USER_KEY_PREFIX = "user:"

class ProjectSyncHandler(FileSystemEventHandler):
    def on_modified(self, event):
        if not event.is_directory:
            self.sync_file(event.src_path)

    def on_created(self, event):
        if event.is_directory:
            self.sync_directory(event.src_path)
        else:
            self.sync_file(event.src_path)

    def on_deleted(self, event):
        self.remove_from_redis(event.src_path)

    def sync_file(self, file_path):
        """Sync a single file to Redis using MultiProjectRedisManager structure"""
        if not file_path.startswith(USER_PROJECTS_PATH):
            return

        rel_path = os.path.relpath(file_path, USER_PROJECTS_PATH)
        parts = rel_path.split(os.sep)
        if len(parts) < 3:
            return

        user_id, project_id, *file_parts = parts
        file_rel_path = os.sep.join(file_parts)

        # Skip unwanted files/directories
        if any(ignored in file_path for ignored in ['node_modules', '.git', 'build', 'dist', '.next']):
            return

        try:
            # Read file content
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            file_size = os.path.getsize(file_path)

            # Create file data matching MultiProjectRedisManager structure
            file_data = {
                'path': file_rel_path,
                'full_path': file_path,
                'size': file_size,
                'content': content,
                'hash': hashlib.md5(content.encode()).hexdigest(),
                'file_type': os.path.splitext(file_path)[1].lower(),
                'last_indexed': datetime.now().isoformat()
            }

            # Store file using correct key structure
            file_key = f"{PROJECT_KEY_PREFIX}user:{user_id}:project:{project_id}:file:{file_rel_path}"
            r.set(file_key, json.dumps(file_data))

            # Update project metadata
            self.update_project_metadata(user_id, project_id, file_rel_path, file_path)

            print(f"[SYNC] Updated Redis: {file_key}")

        except Exception as e:
            print(f"[SYNC ERROR] {file_path}: {e}")

    def update_project_metadata(self, user_id, project_id, file_rel_path, full_path):
        """Update or create project metadata"""
        metadata_key = f"{PROJECT_KEY_PREFIX}user:{user_id}:project:{project_id}:metadata"

        # Get existing metadata or create new
        existing_metadata = r.get(metadata_key)
        if existing_metadata:
            metadata = json.loads(existing_metadata)
            # Update files list if not already there
            if file_rel_path not in metadata.get('files', []):
                metadata['files'].append(file_rel_path)
                metadata['total_files'] = len(metadata['files'])
        else:
            # Create new metadata
            project_path = os.path.dirname(full_path).replace(f"/{file_rel_path}", "")
            metadata = {
                'project_id': project_id,
                'user_id': user_id,
                'project_path': project_path,
                'project_type': self._detect_project_type(project_path),
                'total_files': 1,
                'indexed_at': datetime.now().isoformat(),
                'files': [file_rel_path]
            }

        r.set(metadata_key, json.dumps(metadata))

        # Add to user's projects list
        user_projects_key = f"{USER_KEY_PREFIX}{user_id}:projects"
        r.sadd(user_projects_key, project_id)

    def _detect_project_type(self, project_path):
        """Detect project type (same as MultiProjectRedisManager)"""
        if os.path.exists(os.path.join(project_path, 'package.json')):
            return 'react'
        elif os.path.exists(os.path.join(project_path, 'Gemfile')):
            return 'rails'
        elif (os.path.exists(os.path.join(project_path, 'app')) and
              os.path.exists(os.path.join(project_path, 'config'))):
            return 'rails'
        elif os.path.exists(os.path.join(project_path, 'src')):
            return 'react'
        return 'unknown'

    def sync_directory(self, dir_path):
        """Sync all files in a directory"""
        for root, _, files in os.walk(dir_path):
            for file in files:
                file_path = os.path.join(root, file)
                # Skip unwanted directories
                if any(ignored in file_path for ignored in ['node_modules', '.git', 'build', 'dist', '.next']):
                    continue
                self.sync_file(file_path)

    def remove_from_redis(self, path):
        """Remove deleted file from Redis"""
        rel_path = os.path.relpath(path, USER_PROJECTS_PATH)
        parts = rel_path.split(os.sep)
        if len(parts) < 2:
            return

        user_id, project_id, *file_parts = parts

        if os.path.isdir(path):
            # Project folder deleted - remove all project keys
            pattern = f"{PROJECT_KEY_PREFIX}user:{user_id}:project:{project_id}:*"
            keys = r.keys(pattern)
            if keys:
                r.delete(*keys)
            # Remove from user's projects list
            user_projects_key = f"{USER_KEY_PREFIX}{user_id}:projects"
            r.srem(user_projects_key, project_id)
            print(f"[DELETE] Project removed: {project_id}")
        else:
            # Single file deleted
            file_rel_path = os.sep.join(file_parts)
            file_key = f"{PROJECT_KEY_PREFIX}user:{user_id}:project:{project_id}:file:{file_rel_path}"
            r.delete(file_key)

            # Update metadata to remove file from files list
            metadata_key = f"{PROJECT_KEY_PREFIX}user:{user_id}:project:{project_id}:metadata"
            existing_metadata = r.get(metadata_key)
            if existing_metadata:
                metadata = json.loads(existing_metadata)
                if file_rel_path in metadata.get('files', []):
                    metadata['files'].remove(file_rel_path)
                    metadata['total_files'] = len(metadata['files'])
                    r.set(metadata_key, json.dumps(metadata))

            print(f"[DELETE] File removed: {file_key}")

def initial_sync():
    """Perform a full sync at startup"""
    print("[INIT] Performing initial full sync...")
    handler = ProjectSyncHandler()

    for user_id in os.listdir(USER_PROJECTS_PATH):
        user_dir = os.path.join(USER_PROJECTS_PATH, user_id)
        if os.path.isdir(user_dir):
            for project_id in os.listdir(user_dir):
                project_dir = os.path.join(user_dir, project_id)
                if os.path.isdir(project_dir):
                    print(f"[INIT] Syncing project: user {user_id}, project {project_id}")
                    handler.sync_directory(project_dir)

    print("[INIT] Initial sync completed.")

def watch():
    observer = Observer()
    handler = ProjectSyncHandler()
    observer.schedule(handler, USER_PROJECTS_PATH, recursive=True)
    observer.start()
    print("[WATCH] Watching for changes in:", USER_PROJECTS_PATH)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()

if __name__ == "__main__":
    initial_sync()
    watch()