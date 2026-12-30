"""Container entrypoint for the dispatch service.

Run under uvicorn as app.main:app inside the application image. The
engine is built once from the seeded synthetic city, so a fresh
container always starts from the same fleet and zone geometry.
"""

import os

from .config import ServiceConfig
from .router_api import create_app
from .seed_city import build_city
from .router_api import DispatchEngine


def build_service():
    config = ServiceConfig.from_mapping(dict(os.environ))
    graph, shuttles, chargers, restricted, surge = build_city()
    engine = DispatchEngine(graph, shuttles, chargers, restricted, surge, config=config)
    return create_app(engine), engine


app, engine = build_service()


def health_payload() -> dict:
    return engine.health()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
