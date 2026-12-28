"""Container entrypoint: uvicorn app.main:app on port 8000."""
from .router_api import create_app
from .seed_city import build_engine

app = create_app(build_engine())
