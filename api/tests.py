import uuid
from django.test import TestCase
from rest_framework.test import APIClient
from api.models import Device, Group, GroupMembership, LocationPing


class TetherBackendApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.device_id_1 = str(uuid.uuid4())
        self.device_id_2 = str(uuid.uuid4())

    def test_register_device(self):
        resp = self.client.post('/api/device/register/', {
            'device_id': self.device_id_1,
            'nickname': 'Alice'
        })
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data['nickname'], 'Alice')

    def test_create_and_join_group(self):
        # Create group
        resp = self.client.post('/api/group/create/', {'name': 'Family Trip'})
        self.assertEqual(resp.status_code, 201)
        group_id = resp.data['group_id']
        invite_code = resp.data['invite_code']
        self.assertEqual(len(invite_code), 6)

        # Join group
        join_resp = self.client.post('/api/group/join/', {
            'invite_code': invite_code,
            'device_id': self.device_id_1,
            'nickname': 'Alice'
        })
        self.assertEqual(join_resp.status_code, 201)
        self.assertEqual(join_resp.data['group_id'], group_id)

        # Toggle sharing
        share_resp = self.client.patch(f'/api/device/{self.device_id_1}/sharing/', {
            'group_id': group_id,
            'is_sharing': True
        })
        self.assertEqual(share_resp.status_code, 200)
        self.assertTrue(share_resp.data['is_sharing'])

        # List members
        members_resp = self.client.get(f'/api/group/{group_id}/members/')
        self.assertEqual(members_resp.status_code, 200)
        self.assertEqual(len(members_resp.data), 1)
        self.assertEqual(members_resp.data[0]['nickname'], 'Alice')
        self.assertTrue(members_resp.data[0]['is_sharing'])

        # Leave group
        leave_resp = self.client.post('/api/group/leave/', {
            'device_id': self.device_id_1,
            'group_id': group_id
        })
        self.assertEqual(leave_resp.status_code, 200)

        # Members list should now be empty
        members_resp2 = self.client.get(f'/api/group/{group_id}/members/')
        self.assertEqual(len(members_resp2.data), 0)
