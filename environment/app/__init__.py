"""EV shuttle dispatch service package.

The package is split by operational concern: graph and routing own the
road network, geofence and zones own operating areas, fleet modules own
vehicles and charge state, and the router composes those pieces into
the versioned dispatch surface used by clients.
"""

SERVICE_VERSION = "3.0.0"
SUPPORTED_CLIENT_VERSIONS = (1, 2, 3)

__all__ = ["SERVICE_VERSION", "SUPPORTED_CLIENT_VERSIONS"]
