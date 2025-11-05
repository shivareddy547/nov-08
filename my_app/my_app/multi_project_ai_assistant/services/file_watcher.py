import os
import time
import threading
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from pathlib import Path

class ProjectFileWatcher:
    def __init__(self, web_ui):
        self.web_ui = web_ui
        self.observers = {}
        self.watched_projects = {}

    def start_watching_project(self, user_id: int, project_id: str, project_path: str):
        """Start watching a project for file changes"""
        print(f"🔍 Starting file watcher for project: {project_path}")

        # Stop existing watcher if any
        self.stop_watching_project(user_id, project_id)

        # Create event handler
        event_handler = ProjectFileChangeHandler(
            user_id=user_id,
            project_id=project_id,
            project_path=project_path,
            web_ui=self.web_ui
        )

        # Create and start observer
        observer = Observer()
        observer.schedule(
            event_handler,
            path=project_path,
            recursive=True,
            ignore_patterns=[
                "*/node_modules/*",
                "*/.git/*",
                "*/build/*",
                "*/dist/*",
                "*/.next/*",
                "*/tmp/*",
                "*/log/*",
                "*/vendor/bundle/*",
                "*.pyc",
                "*.log",
                "*.tmp"
            ]
        )

        observer.start()

        # Store references
        key = f"{user_id}_{project_id}"
        self.observers[key] = observer
        self.watched_projects[key] = {
            'user_id': user_id,
            'project_id': project_id,
            'project_path': project_path,
            'last_change_time': time.time()
        }

        print(f"✅ File watcher started for project {project_id}")

    def stop_watching_project(self, user_id: int, project_id: str):
        """Stop watching a project"""
        key = f"{user_id}_{project_id}"

        if key in self.observers:
            self.observers[key].stop()
            self.observers[key].join()
            del self.observers[key]

        if key in self.watched_projects:
            del self.watched_projects[key]

        print(f"🛑 File watcher stopped for project {project_id}")

    def stop_all_watchers(self):
        """Stop all file watchers"""
        for key, observer in self.observers.items():
            observer.stop()
            observer.join()

        self.observers.clear()
        self.watched_projects.clear()
        print("🛑 All file watchers stopped")

class ProjectFileChangeHandler(FileSystemEventHandler):
    def __init__(self, user_id: int, project_id: str, project_path: str, web_ui):
        self.user_id = user_id
        self.project_id = project_id
        self.project_path = project_path
        self.web_ui = web_ui
        self.last_trigger_time = 0
        self.debounce_seconds = 5  # Wait 5 seconds after last change before reindexing

    def on_any_event(self, event):
        """Handle any file system event"""
        if event.is_directory:
            return

        # Skip common files that don't need reindexing
        skip_extensions = {'.log', '.tmp', '.pyc', '.cache', '.swp', '.swo'}
        file_ext = Path(event.src_path).suffix.lower()
        if file_ext in skip_extensions:
            return

        current_time = time.time()

        # Debounce: only trigger if no changes in the last debounce_seconds
        if current_time - self.last_trigger_time > self.debounce_seconds:
            self.last_trigger_time = current_time

            # Schedule reindexing after debounce period
            threading.Timer(
                self.debounce_seconds,
                self.trigger_reindex,
                [event.src_path]
            ).start()

    def trigger_reindex(self, changed_file_path):
        """Trigger reindexing for the project"""
        try:
            print(f"🔄 File change detected: {changed_file_path}")
            print(f"🔍 Triggering auto-reindex for project {self.project_id}")

            # Get project info from database
            from models.database import PostgresDB
            db = PostgresDB(self.web_ui.db_config)
            project = db.get_project_by_id(self.project_id, self.user_id)

            if not project:
                print(f"❌ Project {self.project_id} not found for auto-reindex")
                return

            redis_project_id = project.get('redis_project_id')
            if not redis_project_id:
                print(f"❌ No Redis project ID for auto-reindex")
                return

            # Initialize Redis manager
            redis_manager = MultiProjectRedisManager(self.web_ui.redis_config)

            # Check if project needs reindexing (using the existing smart logic)
            if not redis_manager.is_project_up_to_date(self.project_path, self.user_id, redis_project_id):
                print(f"🔄 Project needs reindexing, starting auto-reindex...")

                # Perform incremental reindex
                result = redis_manager.incremental_reindex(self.user_id, redis_project_id)

                # Notify user via socket
                if self.web_ui.socketio:
                    self.web_ui.socketio.emit('auto_reindex_complete', {
                        'success': True,
                        'project_id': self.project_id,
                        'project_name': project['project_name'],
                        'files_indexed': result.get('total_files', 0),
                        'stats': result.get('indexing_stats', {}),
                        'message': f'Project automatically reindexed after file changes! {result.get("total_files", 0)} files indexed.'
                    }, room=self.user_id)

                print(f"✅ Auto-reindex completed for project {self.project_id}")
            else:
                print(f"ℹ️ Project already up-to-date, skipping auto-reindex")

        except Exception as e:
            print(f"❌ Error in auto-reindex: {e}")
            # Notify user about the error
            if self.web_ui.socketio:
                self.web_ui.socketio.emit('auto_reindex_complete', {
                    'success': False,
                    'project_id': self.project_id,
                    'error': f'Auto-reindex failed: {str(e)}'
                }, room=self.user_id)