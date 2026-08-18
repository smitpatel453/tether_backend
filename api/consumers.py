"""
Django Channels WebSocket consumer for Tether.

WebSocket URL: ws/group/<group_id>/

Protocol (client → server):
  {
    "type": "location_update",
    "device_id": "<uuid>",
    "lat": 12.3456,
    "lng": 78.9012,
    "accuracy": 5.0,
    "speed": 1.4,
    "battery_level": 87,
    "is_charging": false,
    "timestamp": "2024-01-01T12:00:00Z"
  }

Protocol (server → client broadcast):
  Same payload wrapped in:
  {
    "type": "group.update",
    "device_id": "<uuid>",
    "nickname": "Alice",
    "lat": ..., "lng": ..., etc.
  }
"""
import json
import logging
from datetime import datetime, timezone

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.utils import timezone as django_timezone

from .models import Device, Group, GroupMembership, LocationPing

logger = logging.getLogger(__name__)


class GroupLocationConsumer(AsyncWebsocketConsumer):
    """
    Async WebSocket consumer that handles real-time location sharing
    for a single group.  Every connected client is in the channel group
    named  group_<group_id>.
    """

    async def connect(self):
        self.group_id = self.scope['url_route']['kwargs']['group_id']
        self.channel_group_name = f'group_{self.group_id}'

        # Validate group exists
        if not await self._group_exists():
            await self.close(code=4004)
            return

        # Join the channel group
        await self.channel_layer.group_add(
            self.channel_group_name,
            self.channel_name,
        )
        await self.accept()
        logger.debug('WS connected – group %s', self.group_id)

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.channel_group_name,
            self.channel_name,
        )
        logger.debug('WS disconnected – group %s (code %s)', self.group_id, close_code)

    async def receive(self, text_data=None, bytes_data=None):
        """
        Receive a location ping from a device and:
        1. Persist it to the DB (upsert the single LocationPing row).
        2. Update Device.last_seen.
        3. Broadcast the update to all other clients in the group.
        """
        try:
            data = json.loads(text_data)
        except (json.JSONDecodeError, TypeError):
            logger.warning('Invalid JSON from WS client')
            return

        msg_type = data.get('type')
        device_id = data.get('device_id')
        if not device_id:
            return

        if msg_type == 'status_update':
            is_sharing = bool(data.get('is_sharing', False))
            payload = await self._set_sharing_status(device_id, is_sharing)
            if payload is not None:
                await self.channel_layer.group_send(
                    self.channel_group_name,
                    {
                        'type': 'group.update',
                        **payload,
                    },
                )
            return

        if msg_type != 'location_update':
            return

        # Save to DB and get enriched payload
        payload = await self._upsert_ping(data)
        if payload is None:
            return

        # Broadcast to everyone in the group (including sender, so they see echo)
        await self.channel_layer.group_send(
            self.channel_group_name,
            {
                'type': 'group.update',   # maps to group_update method below
                **payload,
            },
        )

    # ------------------------------------------------------------------
    # Channel layer message handlers
    # ------------------------------------------------------------------

    async def group_update(self, event):
        """Forward a group.update message to the WebSocket client."""
        await self.send(text_data=json.dumps(event))

    async def group_renamed(self, event):
        """Forward a group.renamed message to the WebSocket client."""
        await self.send(text_data=json.dumps(event))

    async def group_deleted(self, event):
        """Forward a group.deleted message to the WebSocket client."""
        await self.send(text_data=json.dumps(event))

    # ------------------------------------------------------------------
    # DB helpers (run in thread pool via database_sync_to_async)
    # ------------------------------------------------------------------

    @database_sync_to_async
    def _set_sharing_status(self, device_id, is_sharing):
        try:
            device = Device.objects.get(device_id=device_id)
            group = Group.objects.get(id=self.group_id)
            membership = GroupMembership.objects.get(device=device, group=group)
        except Exception as e:
            logger.warning('Failed to find device/group/membership: %s', e)
            return None

        membership.is_sharing = is_sharing
        membership.save(update_fields=['is_sharing'])
        Device.objects.filter(device_id=device_id).update(last_seen=django_timezone.now())

        ping = LocationPing.objects.filter(device=device, group=group).first()
        return {
            'device_id': str(device.device_id),
            'nickname': device.nickname,
            'is_sharing': membership.is_sharing,
            'lat': ping.lat if ping else None,
            'lng': ping.lng if ping else None,
            'accuracy': ping.accuracy if ping else None,
            'speed': ping.speed if ping else None,
            'battery_level': ping.battery_level if ping else None,
            'is_charging': ping.is_charging if ping else None,
            'timestamp': django_timezone.now().isoformat(),
        }

    @database_sync_to_async
    def _group_exists(self):
        return Group.objects.filter(id=self.group_id).exists()

    @database_sync_to_async
    def _upsert_ping(self, data):
        """
        Upsert LocationPing for this device/group pair.
        Returns a dict payload to broadcast, or None on error.
        """
        device_id = data.get('device_id')
        try:
            device = Device.objects.get(device_id=device_id)
        except Device.DoesNotExist:
            logger.warning('Unknown device_id: %s', device_id)
            return None

        try:
            group = Group.objects.get(id=self.group_id)
        except Group.DoesNotExist:
            return None

        # Verify membership + sharing enabled
        try:
            membership = GroupMembership.objects.get(device=device, group=group)
        except GroupMembership.DoesNotExist:
            logger.warning('Device %s is not a member of group %s', device_id, self.group_id)
            return None

        if not membership.is_sharing:
            membership.is_sharing = True
            membership.save(update_fields=['is_sharing'])

        try:
            lat = float(data.get('lat'))
            lng = float(data.get('lng'))
        except (TypeError, ValueError):
            return None

        # Ignore uninitialized / Null Island (0.0, 0.0) coordinates
        if lat == 0.0 and lng == 0.0:
            return None
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            return None

        accuracy = float(data.get('accuracy', 0))
        speed = float(data.get('speed', 0))
        battery_level = int(data.get('battery_level', 100))
        is_charging = bool(data.get('is_charging', False))

        # Upsert – keep only the latest ping per device per group
        LocationPing.objects.update_or_create(
            device=device,
            group=group,
            defaults={
                'lat': lat,
                'lng': lng,
                'accuracy': accuracy,
                'speed': speed,
                'battery_level': battery_level,
                'is_charging': is_charging,
            },
        )

        # Touch device.last_seen
        Device.objects.filter(device_id=device_id).update(
            last_seen=django_timezone.now()
        )

        return {
            'device_id': str(device.device_id),
            'nickname': device.nickname,
            'is_sharing': membership.is_sharing,
            'lat': lat,
            'lng': lng,
            'accuracy': accuracy,
            'speed': speed,
            'battery_level': battery_level,
            'is_charging': is_charging,
            'timestamp': django_timezone.now().isoformat(),
        }
