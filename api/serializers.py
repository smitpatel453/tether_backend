"""
Serializers for the Tether API.
"""
from rest_framework import serializers
from .models import Device, Group, GroupMembership, LocationPing


# ---------------------------------------------------------------------------
# Device
# ---------------------------------------------------------------------------

class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Device
        fields = ['device_id', 'nickname', 'last_seen', 'created_at']
        read_only_fields = ['last_seen', 'created_at']


class DeviceRegisterSerializer(serializers.Serializer):
    """Used when a device registers / updates its nickname."""
    device_id = serializers.UUIDField()
    nickname = serializers.CharField(max_length=64)


# ---------------------------------------------------------------------------
# Group
# ---------------------------------------------------------------------------

class GroupSerializer(serializers.ModelSerializer):
    created_by = serializers.UUIDField(source='created_by.device_id', read_only=True, allow_null=True)

    class Meta:
        model = Group
        fields = ['id', 'invite_code', 'name', 'created_by', 'created_at']
        read_only_fields = ['id', 'invite_code', 'created_by', 'created_at']


class GroupCreateSerializer(serializers.Serializer):
    """Input payload for POST /api/group/create/"""
    name = serializers.CharField(max_length=128, required=False, allow_blank=True, default='')
    device_id = serializers.UUIDField(required=False, allow_null=True)


class GroupRenameSerializer(serializers.Serializer):
    """Input payload for PATCH /api/group/<id>/rename/"""
    name = serializers.CharField(max_length=128, allow_blank=True)
    device_id = serializers.UUIDField()


class GroupDeleteSerializer(serializers.Serializer):
    """Input payload for DELETE /api/group/<id>/delete/"""
    device_id = serializers.UUIDField()


# ---------------------------------------------------------------------------
# GroupMembership
# ---------------------------------------------------------------------------

class GroupMembershipSerializer(serializers.ModelSerializer):
    device_id = serializers.UUIDField(source='device.device_id', read_only=True)
    nickname = serializers.CharField(source='device.nickname', read_only=True)
    group_id = serializers.IntegerField(source='group.id', read_only=True)
    invite_code = serializers.CharField(source='group.invite_code', read_only=True)

    class Meta:
        model = GroupMembership
        fields = ['device_id', 'nickname', 'group_id', 'invite_code', 'joined_at', 'is_sharing']


class JoinGroupSerializer(serializers.Serializer):
    """Input payload for POST /api/group/join/"""
    invite_code = serializers.CharField(max_length=6)
    device_id = serializers.UUIDField()
    nickname = serializers.CharField(max_length=64)


class LeaveGroupSerializer(serializers.Serializer):
    """Input payload for POST /api/group/leave/"""
    device_id = serializers.UUIDField()
    group_id = serializers.IntegerField()


class SharingToggleSerializer(serializers.Serializer):
    """Input payload for PATCH /api/device/<device_id>/sharing/"""
    group_id = serializers.IntegerField()
    is_sharing = serializers.BooleanField()


# ---------------------------------------------------------------------------
# LocationPing
# ---------------------------------------------------------------------------

class LocationPingSerializer(serializers.ModelSerializer):
    class Meta:
        model = LocationPing
        fields = ['lat', 'lng', 'accuracy', 'speed', 'battery_level', 'is_charging', 'timestamp']
        read_only_fields = ['timestamp']


# ---------------------------------------------------------------------------
# Member list (composite read response)
# ---------------------------------------------------------------------------

class MemberDetailSerializer(serializers.Serializer):
    """Read-only composite view of a group member shown on the map screen."""
    device_id = serializers.UUIDField()
    nickname = serializers.CharField()
    is_sharing = serializers.BooleanField()
    last_seen = serializers.DateTimeField()
    # Location (may be null if no ping yet)
    lat = serializers.FloatField(allow_null=True)
    lng = serializers.FloatField(allow_null=True)
    accuracy = serializers.FloatField(allow_null=True)
    speed = serializers.FloatField(allow_null=True)
    battery_level = serializers.IntegerField(allow_null=True)
    is_charging = serializers.BooleanField(allow_null=True)
    ping_timestamp = serializers.DateTimeField(allow_null=True)
