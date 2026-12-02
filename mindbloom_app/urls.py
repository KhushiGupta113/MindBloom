from django.urls import path
from . import views

urlpatterns = [
    # Authentication & Root Entry
    path('', views.login_view, name='login'),
    path('login/', views.login_view, name='login_page'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),

    # Core Screen Routes
    path('home/', views.home_view, name='home'),
    path('games/', views.games_library_view, name='games_library'),
    path('games/memory-match/', views.memory_match_view, name='memory_match'),
    path('games/sequence/', views.sequence_view, name='sequence_game'),
    path('games/picture-recognition/', views.picture_recognition_view, name='picture_recognition'),
    path('games/word-recall/', views.word_recall_view, name='word_recall'),
    path('games/garden/', views.garden_view, name='garden_game'),
    path('games/completion/', views.game_completion_view, name='game_completion'),

    # Memories & Scrapbook
    path('memories/', views.memories_view, name='memories'),
    path('memories/add/', views.add_memory_view, name='add_memory'),

    # Caregiver Circle
    path('caregiver/', views.caregiver_view, name='caregiver'),
    path('caregiver/send-audio/', views.send_audio_message_view, name='send_audio_message'),
    path('caregiver/add-reminder/', views.caregiver_add_reminder_view, name='caregiver_add_reminder'),
    path('caregiver/delete-reminder/<int:reminder_id>/', views.caregiver_delete_reminder_view, name='caregiver_delete_reminder'),
    path('caregiver/add-memory/', views.caregiver_add_memory_view, name='caregiver_add_memory'),
    path('caregiver/link-patient/', views.caregiver_link_patient_view, name='caregiver_link_patient'),
    path('caregiver/update-phone/', views.caregiver_update_phone_view, name='caregiver_update_phone'),
    path('api/delete-audio/<int:message_id>/', views.delete_audio_message_view, name='delete_audio_message'),
    path('api/delete-memory/<int:memory_id>/', views.delete_memory_view, name='delete_memory'),

    # APIs & Controls
    path('api/save-game/', views.save_game_api, name='save_game_api'),
    path('api/toggle-reminder/<int:reminder_id>/', views.toggle_reminder_api, name='toggle_reminder_api'),
    path('api/set-language/', views.set_language_api, name='set_language'),
    path('api/tts/', views.tts_audio_api, name='tts_audio_api'),
    path('switch-profile/<str:role>/', views.switch_profile_view, name='switch_profile'),

    # Database Verification (Neon / PostgreSQL)
    path('neon/', views.db_version, name='db_version'),
]
