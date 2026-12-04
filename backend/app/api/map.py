"""Map API — digital twin objects."""
import logging

from fastapi import APIRouter

from ..services import gis_engine

logger = logging.getLogger("skynet.api.map")
router = APIRouter(prefix="/api/map", tags=["map"])


@router.get("/objects")
def map_objects():
    """City digital twin GeoJSON + center/zoom + data provenance."""
    return gis_engine.city_objects_for_api()
