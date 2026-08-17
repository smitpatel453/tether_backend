"""
REST URL patterns for the Tether API.
All mounted under /api/ by the root urls.py.
"""
from django.urls import path
from . import views

urlpatterns = [
    # Device
    path('device/register/', views.register_device, name='device-register'),
    path('device/<uuid:device_id>/sharing/', views.toggle_sharing, name='device-sharing'),

    # Group
    path('group/create/', views.create_group, name='group-create'),
    path('group/join/', views.join_group, name='group-join'),
    path('group/leave/', views.leave_group, name='group-leave'),
    path('group/<int:group_id>/rename/', views.rename_group, name='group-rename'),
    path('group/<int:group_id>/delete/', views.delete_group, name='group-delete'),
    path('group/<int:group_id>/members/', views.group_members, name='group-members'),
    # Weather proxy (OpenWeatherMap via .env)
    path('weather/', views.get_weather, name='weather'),
]
