# tether_backend/api/throttles.py
from rest_framework.throttling import ScopedRateThrottle


class DeviceOrIpRateThrottle(ScopedRateThrottle):
    """
    Throttles requests based on device_id from request body/headers if present,
    falling back to client IP address for requests without a device_id.
    This prevents NAT/shared-WiFi users from colliding while stopping abuse.
    """

    def get_cache_key(self, request, view):
        if self.scope is None:
            return None

        # Try to identify by device_id
        ident = None
        if hasattr(request, 'data') and isinstance(request.data, dict):
            ident = request.data.get('device_id')

        if not ident:
            ident = request.headers.get('X-Device-Id')

        if not ident:
            ident = self.get_ident(request)

        return self.cache_format % {
            'scope': self.scope,
            'ident': ident,
        }
