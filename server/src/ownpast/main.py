import time

from fastapi import FastAPI
from fastapi.routing import APIRoute

from ownpast import __version__
from ownpast.agent import launch_for, refresh_plugin
from ownpast.config import Settings
from ownpast.curation.router import router as curation_router
from ownpast.git import GitCommitter
from ownpast.handoff.router import router as handoff_router
from ownpast.handoff.store import HandoffStore
from ownpast.health.router import code_commit
from ownpast.health.router import router as health_router
from ownpast.identities.registry import IdentityRegistry
from ownpast.identities.router import router as identities_router
from ownpast.journal.router import router as journal_router
from ownpast.journal.service import JournalService
from ownpast.journal.store import FileJournalStore
from ownpast.memory.router import router as memory_router
from ownpast.memory.service import MemoryService
from ownpast.platform.browser import open_url
from ownpast.preferences.router import router as preferences_router
from ownpast.preferences.store import PreferencesStore
from ownpast.reports.router import router as reports_router
from ownpast.restart import schedule_restart, schedule_stop
from ownpast.ui.router import router as ui_router
from ownpast.ui_build import build_ui


def _operation_id(route: APIRoute) -> str:
    return route.name


def create_app(settings: Settings, token: str) -> FastAPI:
    app = FastAPI(
        title="Ownpast",
        summary="Not just an agent. An agent with a past.",
        version=__version__,
        generate_unique_id_function=_operation_id,
    )
    code_commit()
    refresh_plugin(settings)
    app.state.settings = settings
    app.state.token = token
    app.state.started = int(time.time())
    app.state.restart = schedule_restart
    app.state.stop = schedule_stop
    app.state.build_ui = lambda: build_ui(settings.ui_dir)
    registry = IdentityRegistry(settings, token, GitCommitter())
    app.state.registry = registry
    app.state.journal_service = JournalService(FileJournalStore(), registry.roots_for, GitCommitter())
    app.state.memory_service = MemoryService(registry, GitCommitter())
    app.state.preferences = PreferencesStore(settings.state_dir)
    app.state.open_url = open_url
    preferences = app.state.preferences
    app.state.handoff = HandoffStore(settings.state_dir)
    app.state.launch = lambda persona: launch_for(
        persona, preferences.agent_config(persona), settings, registry.stored_token
    )
    app.include_router(health_router)
    app.include_router(reports_router)
    app.include_router(identities_router)
    app.include_router(journal_router)
    app.include_router(memory_router)
    app.include_router(curation_router)
    app.include_router(handoff_router)
    app.include_router(preferences_router)
    app.include_router(ui_router)
    return app
