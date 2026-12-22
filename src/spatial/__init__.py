"""OpenBridge Spatial MR/AR backend layer (Meta Quest 3/3S, Quest 2, Quest 1 WebXR)."""
from __future__ import annotations

from src.spatial.anchors import (
    CATEGORY_ARCHETYPES,
    DEFAULT_LOCAL_BOUNDS,
    DEFAULT_ROTATION,
    SpatialAnchor,
    SpatialAnchorStore,
)
from src.spatial.demo_director import (
    ACT_METADATA,
    ACT_ORDER,
    DEMO_OPERATOR_ALLOWED_PRIMITIVES,
    DEMO_OPERATOR_BLOCKED_PRIMITIVES,
    MIN_INTERVAL_S,
    SLIDER_BURST,
    DemoAct,
    DemoDirector,
    SliderBurstGuard,
    SpatialRbacPolicy,
    SpatialRole,
    is_slider_command,
)
from src.spatial.gateway import (
    ALLOWED_GET_ROUTES,
    ALLOWED_POST_ROUTES,
    DEFAULT_SESSION_TTL_S,
    DEFAULT_SPATIAL_PORT,
    MAX_BODY_BYTES,
    SpatialGateway,
    validate_bind_ip,
)

__all__ = [
    "ACT_METADATA",
    "ACT_ORDER",
    "ALLOWED_GET_ROUTES",
    "ALLOWED_POST_ROUTES",
    "CATEGORY_ARCHETYPES",
    "DEFAULT_LOCAL_BOUNDS",
    "DEFAULT_ROTATION",
    "DEFAULT_SESSION_TTL_S",
    "DEFAULT_SPATIAL_PORT",
    "DEMO_OPERATOR_ALLOWED_PRIMITIVES",
    "DEMO_OPERATOR_BLOCKED_PRIMITIVES",
    "MAX_BODY_BYTES",
    "MIN_INTERVAL_S",
    "SLIDER_BURST",
    "DemoAct",
    "DemoDirector",
    "SliderBurstGuard",
    "SpatialAnchor",
    "SpatialAnchorStore",
    "SpatialGateway",
    "SpatialRbacPolicy",
    "SpatialRole",
    "is_slider_command",
    "validate_bind_ip",
]
