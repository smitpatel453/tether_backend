"""
Tether backend models.

Device        – a phone identified by a UUID generated on first app launch.
Group         – a group of devices sharing location, identified by a 6-char invite code.
GroupMembership – links a device to a group (with sharing toggle).
LocationPing  – stores the LATEST ping only (no history) per device per group.
"""
import uuid
import random
import string

from django.db import models


def _generate_invite_code():
    """Generate a random 6-character alphanumeric invite code."""
    chars = string.ascii_uppercase + string.digits
    while True:
        code = ''.join(random.choices(chars, k=6))
        if not Group.objects.filter(invite_code=code).exists():
            return code


class Device(models.Model):
    """Represents a unique mobile device (anonymous, no auth)."""
    device_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nickname = models.CharField(max_length=64)
    last_seen = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.nickname} ({self.device_id})"


class Group(models.Model):
    """A location-sharing group identified by a short invite code."""
    invite_code = models.CharField(max_length=6, unique=True)
    name = models.CharField(max_length=128, blank=True, default='')
    created_by = models.ForeignKey('Device', on_delete=models.SET_NULL, null=True, blank=True, related_name='created_groups')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Group'

    def save(self, *args, **kwargs):
        if not self.invite_code:
            self.invite_code = _generate_invite_code()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name or 'Unnamed'} ({self.invite_code})"


class GroupMembership(models.Model):
    """Links a device to a group. Tracks sharing state."""
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='memberships')
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name='memberships')
    joined_at = models.DateTimeField(auto_now_add=True)
    is_sharing = models.BooleanField(default=False)  # off by default – user must enable

    class Meta:
        unique_together = ('device', 'group')

    def __str__(self):
        return f"{self.device.nickname} in {self.group.invite_code}"


class LocationPing(models.Model):
    """
    Stores the LATEST location ping per device per group only.
    No location history is retained (privacy-first design).
    """
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='pings')
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name='pings')
    lat = models.FloatField()
    lng = models.FloatField()
    accuracy = models.FloatField(default=0.0)   # metres
    speed = models.FloatField(default=0.0)       # m/s  (used to derive movement status)
    battery_level = models.PositiveSmallIntegerField(default=100)  # 0-100
    is_charging = models.BooleanField(default=False)
    timestamp = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('device', 'group')   # only one row per device/group pair

    def __str__(self):
        return f"{self.device.nickname} @ ({self.lat}, {self.lng})"
