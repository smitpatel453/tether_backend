"""
Admin registration for Tether models.
"""
from django.contrib import admin
from .models import Device, Group, GroupMembership, LocationPing


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ['device_id', 'nickname', 'last_seen', 'created_at']
    search_fields = ['nickname', 'device_id']


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'invite_code', 'created_at']
    search_fields = ['name', 'invite_code']


@admin.register(GroupMembership)
class GroupMembershipAdmin(admin.ModelAdmin):
    list_display = ['device', 'group', 'joined_at', 'is_sharing']
    list_filter = ['is_sharing']


@admin.register(LocationPing)
class LocationPingAdmin(admin.ModelAdmin):
    list_display = ['device', 'group', 'lat', 'lng', 'speed', 'battery_level', 'is_charging', 'timestamp']
