"""
REST API views for Tether.

Endpoints:
  POST   /api/device/register/               – register/update device nickname
  POST   /api/group/create/                  – create a new group
  POST   /api/group/join/                    – join a group by invite code
  POST   /api/group/leave/                   – leave a group
  GET    /api/group/<group_id>/members/      – list members with latest location
  PATCH  /api/device/<device_id>/sharing/    – toggle sharing on/off for a group
"""
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response

from .models import Device, Group, GroupMembership, LocationPing
from .serializers import (
    DeviceRegisterSerializer,
    GroupSerializer,
    GroupCreateSerializer,
    GroupRenameSerializer,
    GroupDeleteSerializer,
    JoinGroupSerializer,
    LeaveGroupSerializer,
    SharingToggleSerializer,
    MemberDetailSerializer,
)
from .throttles import DeviceOrIpRateThrottle


class GroupCreateThrottle(DeviceOrIpRateThrottle):
    scope = 'group_create'


class GroupJoinThrottle(DeviceOrIpRateThrottle):
    scope = 'group_join'


# ---------------------------------------------------------------------------
# Device registration / update
# ---------------------------------------------------------------------------

@api_view(['POST'])
def register_device(request):
    """
    POST /api/device/register/
    Body: { device_id, nickname }
    Creates the device if it doesn't exist, or updates the nickname.
    Returns the device record.
    """
    ser = DeviceRegisterSerializer(data=request.data)
    ser.is_valid(raise_exception=True)

    device, created = Device.objects.update_or_create(
        device_id=ser.validated_data['device_id'],
        defaults={'nickname': ser.validated_data['nickname']},
    )
    return Response(
        {'device_id': str(device.device_id), 'nickname': device.nickname},
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


# ---------------------------------------------------------------------------
# Group endpoints
# ---------------------------------------------------------------------------

@api_view(['POST'])
@throttle_classes([GroupCreateThrottle])
def create_group(request):
    """
    POST /api/group/create/
    Body: { name (optional), device_id (optional) }
    Creates a group with a random 6-char invite code.
    """
    ser = GroupCreateSerializer(data=request.data)
    ser.is_valid(raise_exception=True)

    device = None
    device_id = ser.validated_data.get('device_id')
    if device_id:
        device, _ = Device.objects.get_or_create(
            device_id=device_id,
            defaults={'nickname': 'Anonymous'},
        )

    group = Group.objects.create(
        name=ser.validated_data.get('name', ''),
        created_by=device,
    )
    return Response(
        {
            'group_id': group.id,
            'invite_code': group.invite_code,
            'name': group.name,
            'created_by': str(group.created_by.device_id) if group.created_by else None,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(['POST'])
@throttle_classes([GroupJoinThrottle])
def join_group(request):
    """
    POST /api/group/join/
    Body: { invite_code, device_id, nickname }
    Creates the device if needed, adds it to the group membership.
    Returns group details.
    """
    ser = JoinGroupSerializer(data=request.data)
    ser.is_valid(raise_exception=True)

    invite_code = ser.validated_data['invite_code'].upper()
    group = get_object_or_404(Group, invite_code=invite_code)

    device, _ = Device.objects.update_or_create(
        device_id=ser.validated_data['device_id'],
        defaults={'nickname': ser.validated_data['nickname']},
    )

    membership, created = GroupMembership.objects.get_or_create(
        device=device,
        group=group,
    )

    return Response(
        {
            'group_id': group.id,
            'invite_code': group.invite_code,
            'name': group.name,
            'created_by': str(group.created_by.device_id) if group.created_by else None,
            'created': created,
        },
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@api_view(['PATCH'])
def rename_group(request, group_id):
    """
    PATCH /api/group/<group_id>/rename/
    Body: { name, device_id }
    Renames a group if device_id is a valid member.
    """
    ser = GroupRenameSerializer(data=request.data)
    ser.is_valid(raise_exception=True)

    group = get_object_or_404(Group, id=group_id)
    device_id = ser.validated_data['device_id']

    # Validate that the caller is a member of the group
    is_member = GroupMembership.objects.filter(group=group, device__device_id=device_id).exists()
    if not is_member:
        return Response(
            {'detail': 'Only group members can rename the group.'},
            status=status.HTTP_403_FORBIDDEN,
        )

    group.name = ser.validated_data['name'].strip()
    group.save(update_fields=['name'])

    # Broadcast rename event to Channels group
    channel_layer = get_channel_layer()
    if channel_layer:
        async_to_sync(channel_layer.group_send)(
            f'group_{group.id}',
            {
                'type': 'group.renamed',
                'group_id': group.id,
                'name': group.name,
            },
        )

    return Response(
        {
            'group_id': group.id,
            'invite_code': group.invite_code,
            'name': group.name,
            'created_by': str(group.created_by.device_id) if group.created_by else None,
        },
        status=status.HTTP_200_OK,
    )


@api_view(['DELETE'])
def delete_group(request, group_id):
    """
    DELETE /api/group/<group_id>/delete/
    Body: { device_id }
    Deletes the group (only creator can delete).
    """
    ser = GroupDeleteSerializer(data=request.data)
    ser.is_valid(raise_exception=True)

    group = get_object_or_404(Group, id=group_id)
    device_id = ser.validated_data['device_id']

    # If created_by is set, only allow the creator to delete
    if group.created_by and group.created_by.device_id != device_id:
        return Response(
            {'detail': 'Only the group creator can delete this group.'},
            status=status.HTTP_403_FORBIDDEN,
        )

    # Broadcast deletion event before database cascade
    channel_layer = get_channel_layer()
    if channel_layer:
        async_to_sync(channel_layer.group_send)(
            f'group_{group.id}',
            {
                'type': 'group.deleted',
                'group_id': group.id,
                'invite_code': group.invite_code,
            },
        )

    group.delete()
    return Response({'status': 'deleted', 'group_id': group_id}, status=status.HTTP_200_OK)


@api_view(['POST'])
def leave_group(request):
    """
    POST /api/group/leave/
    Body: { device_id, group_id }
    Removes membership and the device's latest location ping for that group.
    """
    ser = LeaveGroupSerializer(data=request.data)
    ser.is_valid(raise_exception=True)

    device = get_object_or_404(Device, device_id=ser.validated_data['device_id'])
    group = get_object_or_404(Group, id=ser.validated_data['group_id'])

    GroupMembership.objects.filter(device=device, group=group).delete()
    LocationPing.objects.filter(device=device, group=group).delete()

    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                f'group_{group.id}',
                {
                    'type': 'group.update',
                    'device_id': str(device.device_id),
                    'nickname': device.nickname,
                    'is_sharing': False,
                    'is_left': True,
                    'timestamp': django_timezone.now().isoformat(),
                },
            )
    except Exception:
        pass

    return Response({'detail': 'Left group successfully.'}, status=status.HTTP_200_OK)


@api_view(['GET'])
def group_members(request, group_id):
    """
    GET /api/group/<group_id>/members/
    Returns all members of the group with their latest ping data.
    """
    group = get_object_or_404(Group, id=group_id)
    memberships = GroupMembership.objects.filter(group=group).select_related('device')

    data = []
    for m in memberships:
        ping = LocationPing.objects.filter(device=m.device, group=group).first()
        data.append({
            'device_id': str(m.device.device_id),
            'nickname': m.device.nickname,
            'is_sharing': m.is_sharing,
            'last_seen': m.device.last_seen,
            'lat': ping.lat if ping else None,
            'lng': ping.lng if ping else None,
            'accuracy': ping.accuracy if ping else None,
            'speed': ping.speed if ping else None,
            'battery_level': ping.battery_level if ping else None,
            'is_charging': ping.is_charging if ping else None,
            'ping_timestamp': ping.timestamp if ping else None,
        })

    ser = MemberDetailSerializer(data, many=True)
    return Response(ser.data)


# ---------------------------------------------------------------------------
# Device sharing toggle
# ---------------------------------------------------------------------------

@api_view(['PATCH'])
def toggle_sharing(request, device_id):
    """
    PATCH /api/device/<device_id>/sharing/
    Body: { group_id, is_sharing }
    Toggles the is_sharing flag on the membership row and broadcasts status.
    """
    ser = SharingToggleSerializer(data=request.data)
    ser.is_valid(raise_exception=True)

    device = get_object_or_404(Device, device_id=device_id)
    group = get_object_or_404(Group, id=ser.validated_data['group_id'])
    membership = get_object_or_404(GroupMembership, device=device, group=group)

    membership.is_sharing = ser.validated_data['is_sharing']
    membership.save(update_fields=['is_sharing'])

    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer
        channel_layer = get_channel_layer()
        if channel_layer:
            ping = LocationPing.objects.filter(device=device, group=group).first()
            async_to_sync(channel_layer.group_send)(
                f'group_{group.id}',
                {
                    'type': 'group.update',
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
                },
            )
    except Exception:
        pass

    return Response({'is_sharing': membership.is_sharing})


# ---------------------------------------------------------------------------
# Weather Proxy Endpoint (uses OPENWEATHER_API_KEY from .env / settings)
# ---------------------------------------------------------------------------

@api_view(['GET'])
def get_weather(request):
    """
    GET /api/weather/?lat={lat}&lng={lng}
    Proxies request to OpenWeatherMap using OPENWEATHER_API_KEY from .env.
    """
    import json
    import urllib.request
    from django.conf import settings

    lat = request.query_params.get('lat')
    lng = request.query_params.get('lng')

    if not lat or not lng:
        return Response({'detail': 'lat and lng query parameters are required'}, status=status.HTTP_400_BAD_REQUEST)

    api_key = getattr(settings, 'OPENWEATHER_API_KEY', '')  # ← no real key here, ever

    if not api_key:
        return Response(
            {'detail': 'Weather service is not configured'},
            status=status.HTTP_503_SERVICE_UNAVAILABLE
        )
    url = f'https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lng}&appid={api_key}&units=metric'

    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Tether/1.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode('utf-8'))
                return Response(data, status=status.HTTP_200_OK)
            return Response({'detail': 'Weather provider returned error'}, status=resp.status)
    except Exception as e:
        return Response({'detail': 'Unable to fetch weather from provider'}, status=status.HTTP_502_BAD_GATEWAY)

