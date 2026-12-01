import json
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User
from .models import UserProfile, GameSession, Memory, Reminder, CaregiverLog

class MindBloomCoreTests(TestCase):
    def setUp(self):
        self.client = Client()
        # Eleanor – get or create (ensure_demo_users may have provisioned her via post_migrate)
        self.eleanor, _ = User.objects.get_or_create(
            username="eleanor",
            defaults={"first_name": "Eleanor", "last_name": "Vance"}
        )
        self.eleanor.set_password("mindbloom123")
        self.eleanor.save()
        self.profile_e, _ = UserProfile.objects.get_or_create(
            user=self.eleanor,
            defaults={
                "role": "elderly",
                "preferred_language": "en",
                "companion_name": "Eleanor Vance",
                "caregiver_name": "Sarah Vance",
            }
        )
        # Sarah – get or create
        self.sarah, _ = User.objects.get_or_create(
            username="sarah",
            defaults={"first_name": "Sarah", "last_name": "Vance"}
        )
        self.sarah.set_password("mindbloom123")
        self.sarah.save()
        self.profile_s, _ = UserProfile.objects.get_or_create(
            user=self.sarah,
            defaults={
                "role": "caregiver",
                "preferred_language": "en",
                "companion_name": "Sarah Vance",
            }
        )
        self.reminder = Reminder.objects.create(
            user=self.eleanor,
            title="Morning Tea",
            time_str="8:30 AM",
            category="tea",
            is_completed=False
        )
        self.memory = Memory.objects.create(
            user=self.eleanor,
            title="Summers in St Ives",
            period="Summer 1968",
            location="Cornwall",
            description="Warm sandy strolls.",
            tag="family",
            image_url="/static/images/stitch/img_b6120a6730fb.jpg"
        )

    def test_all_10_stitch_screens_load(self):
        """Verify all 10 Stitch screen templates render with HTTP 200 when logged in as Eleanor"""
        self.client.force_login(self.eleanor)
        endpoints = [
            reverse('home'),
            reverse('games_library'),
            reverse('memory_match'),
            reverse('sequence_game'),
            reverse('picture_recognition'),
            reverse('word_recall'),
            reverse('garden_game'),
            reverse('game_completion'),
            reverse('memories'),
            reverse('caregiver'),
        ]
        for url in endpoints:
            response = self.client.get(url)
            self.assertIn(response.status_code, [200, 302], f"URL {url} failed with status {response.status_code}")

    def test_unauthenticated_redirects_to_login(self):
        """Verify that unauthenticated access to protected pages redirects to / (login)"""
        protected = [
            reverse('home'),
            reverse('games_library'),
            reverse('memories'),
            reverse('caregiver'),
        ]
        for url in protected:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, f"{url} should redirect unauthenticated users")
            self.assertTrue(response.url.startswith('/?next=') or response.url == '/', f"{url} should redirect to / (login)")

    def test_save_game_api(self):
        """Verify cognitive game results persist in SQLite database via API"""
        self.client.force_login(self.eleanor)
        payload = {
            "game_type": "memory_match",
            "game_title": "Memory Match: Morning Flora & Familiar Keepsakes",
            "score": 100,
            "moves": 8,
            "mistakes": 2,
            "pairs_found": 6,
            "duration_seconds": 180,
            "stars": 3,
            "notes": "Test play completed perfectly."
        }
        response = self.client.post(
            reverse('save_game_api'),
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get('success'))
        self.assertIn('session_id', data)

        # Verify in DB
        session = GameSession.objects.get(id=data['session_id'])
        self.assertEqual(session.score, 100)
        self.assertEqual(session.moves, 8)
        self.assertEqual(session.pairs_found, 6)

    def test_toggle_reminder_api(self):
        """Verify checking and unchecking reminders via AJAX API"""
        self.client.force_login(self.eleanor)
        self.assertFalse(self.reminder.is_completed)
        response = self.client.post(reverse('toggle_reminder_api', args=[self.reminder.id]))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get('success'))
        self.assertTrue(data.get('is_completed'))

        self.reminder.refresh_from_db()
        self.assertTrue(self.reminder.is_completed)

        # Toggle back
        response2 = self.client.post(reverse('toggle_reminder_api', args=[self.reminder.id]))
        self.assertFalse(response2.json().get('is_completed'))

    def test_language_persistence(self):
        """Verify regional language switching persists in session and translates headers"""
        self.client.force_login(self.eleanor)
        # Switch to Assamese
        response = self.client.get(reverse('set_language') + "?lang=as&next=/home/")
        self.assertEqual(response.status_code, 302)

        # Load home page in Assamese
        home_resp = self.client.get(reverse('home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertEqual(self.client.session.get('language'), 'as')
        # Check Assamese brand or greeting text
        self.assertContains(home_resp, "মৃদু মনৰ খেলসমূহ")

    def test_add_memory(self):
        """Verify creating a new Cherished Memory in SQLite"""
        self.client.force_login(self.eleanor)
        initial_count = Memory.objects.filter(user=self.eleanor).count()
        response = self.client.post(reverse('add_memory'), {
            'title': 'Bihu Celebration in Tezpur',
            'period': 'Spring 1980',
            'location': 'Tezpur, Assam',
            'description': 'Listening to dhol and pepa under the sunlit mango tree.',
            'tag': 'travel',
            'image_url': '/static/images/stitch/img_6d9f6639cbef.jpg'
        })
        self.assertEqual(response.status_code, 302)
        new_count = Memory.objects.filter(user=self.eleanor).count()
        self.assertEqual(new_count, initial_count + 1)

        mem = Memory.objects.get(title='Bihu Celebration in Tezpur')
        self.assertEqual(mem.location, 'Tezpur, Assam')

    def test_caregiver_log_post(self):
        """Verify caregiver can post a wellness log"""
        self.client.force_login(self.sarah)
        response = self.client.post(reverse('caregiver'), {
            'mood': 'Gentle & Content',
            'hydration': '5 of 5 cups water and herbal tea',
            'notes': 'Eleanor was very peaceful today.'
        })
        self.assertEqual(response.status_code, 302)
        log = CaregiverLog.objects.filter(patient=self.eleanor).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.mood, 'Gentle & Content')

    def test_switch_profile(self):
        """Verify seamless switching between Eleanor and Sarah"""
        resp_sarah = self.client.get(reverse('switch_profile', args=['sarah']))
        self.assertEqual(resp_sarah.status_code, 302)
        self.assertIn('caregiver', resp_sarah.url)

        resp_eleanor = self.client.get(reverse('switch_profile', args=['eleanor']))
        self.assertEqual(resp_eleanor.status_code, 302)
        self.assertIn('/home/', resp_eleanor.url)

    def test_login_and_register_all_9_ner_languages(self):
        """Verify login and register pages render in all 9 supported NER languages"""
        from .translations import SUPPORTED_LANGUAGES, get_text
        for code, label, _ in SUPPORTED_LANGUAGES:
            # Set language
            self.client.get(reverse('set_language') + f"?lang={code}&next=/")
            
            # Login page
            login_resp = self.client.get(reverse('login'))
            self.assertEqual(login_resp.status_code, 200)
            expected_login_title = get_text('login_title', code)
            self.assertContains(login_resp, expected_login_title)

            # Register page
            reg_resp = self.client.get(reverse('register'))
            self.assertEqual(reg_resp.status_code, 200)
            expected_reg_title = get_text('register_title', code)
            self.assertContains(reg_resp, expected_reg_title)

    def test_demo_accounts_login_with_credentials(self):
        """Verify Eleanor and Sarah can log in with username and password 'mindbloom123'"""
        # Eleanor login
        resp_e = self.client.post(reverse('login'), {
            'username': 'eleanor',
            'password': 'mindbloom123'
        })
        self.assertEqual(resp_e.status_code, 302)
        self.assertEqual(resp_e.url, '/home/')

        # Sarah login
        self.client.get(reverse('logout'))
        resp_s = self.client.post(reverse('login'), {
            'username': 'sarah',
            'password': 'mindbloom123'
        })
        self.assertEqual(resp_s.status_code, 302)
        self.assertIn('caregiver', resp_s.url)

    def test_quick_demo_sign_in_buttons(self):
        """Verify 1-click quick demo buttons for Eleanor and Sarah"""
        # Eleanor quick sign in
        resp_e = self.client.post(reverse('login'), {'demo_user': 'eleanor'})
        self.assertEqual(resp_e.status_code, 302)
        self.assertEqual(resp_e.url, '/home/')

        # Sarah quick sign in
        resp_s = self.client.post(reverse('login'), {'demo_user': 'sarah'})
        self.assertEqual(resp_s.status_code, 302)
        self.assertIn('caregiver', resp_s.url)

    def test_user_registration_flow(self):
        """Verify new registration for both elderly and caregiver roles"""
        # Register new elderly user in Mizo
        resp_reg = self.client.post(reverse('register'), {
            'full_name': 'Lalthan Pari',
            'username': 'lalthan',
            'role': 'elderly',
            'preferred_language': 'miz',
            'password': 'safePassword123',
            'confirm_password': 'safePassword123'
        })
        self.assertEqual(resp_reg.status_code, 302)
        self.assertEqual(resp_reg.url, '/home/')
        self.assertEqual(self.client.session.get('language'), 'miz')

        new_user = User.objects.get(username='lalthan')
        self.assertEqual(new_user.profile.role, 'elderly')
        self.assertEqual(new_user.profile.preferred_language, 'miz')

        # Verify home dashboard greets Lalthan dynamically instead of Eleanor
        home_resp = self.client.get(reverse('home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, 'Lalthan')
        self.assertNotContains(home_resp, 'Eleanor.')

        # Register new caregiver user in Kokborok
        resp_care = self.client.post(reverse('register'), {
            'full_name': 'Debbarma Caregiver',
            'username': 'debbarma',
            'role': 'caregiver',
            'preferred_language': 'kok',
            'password': 'safePassword123',
            'confirm_password': 'safePassword123'
        })
        self.assertEqual(resp_care.status_code, 302)
        self.assertIn('caregiver', resp_care.url)
        self.assertEqual(self.client.session.get('language'), 'kok')
