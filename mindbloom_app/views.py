import json
import random
import string
import urllib.request
import urllib.parse
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.models import User
from django.contrib.auth import login, logout, authenticate
from django.db import connection
from django.utils import timezone
from .models import UserProfile, GameSession, Memory, Reminder, CaregiverLog, CaregiverMessage
from .translations import SUPPORTED_LANGUAGES, get_text

def generate_patient_code():
    """Generate a unique 6-character alphanumeric code for an elderly patient."""
    while True:
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        if not UserProfile.objects.filter(patient_code=code).exists():
            return code

def get_current_lang(request):
    lang = request.session.get('language')
    if not lang:
        if request.user.is_authenticated and hasattr(request.user, 'profile'):
            lang = request.user.profile.preferred_language
        else:
            lang = 'en'
    return lang

_DYNAMIC_TRANSLATION_CACHE = {}

_TRANSLATE_LANG_MAP = {
    'as': 'as',
    'ne': 'ne',
    'mni': 'mni-Mtei',
    'kha': 'kha',
    'miz': 'lus',
    'lus': 'lus',
    'bodo': 'hi',
    'brx': 'hi',
}

def translate_dynamic_text(text, lang):
    """Translate user-created text into the selected language using keyless Google Translate with caching."""
    if not text or not lang or lang == 'en':
        return text
    tl = _TRANSLATE_LANG_MAP.get(lang.lower())
    if not tl:
        return text
    cache_key = (text, tl)
    if cache_key in _DYNAMIC_TRANSLATION_CACHE:
        return _DYNAMIC_TRANSLATION_CACHE[cache_key]
    try:
        url = (
            "https://translate.googleapis.com/translate_a/single"
            f"?client=gtx&sl=auto&tl={urllib.parse.quote(tl)}&dt=t&q={urllib.parse.quote(text)}"
        )
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            translated = ''.join(seg[0] for seg in data[0] if seg and seg[0])
            if translated:
                _DYNAMIC_TRANSLATION_CACHE[cache_key] = translated
                return translated
    except Exception:
        pass
    return text

def localize_reminders_and_memories(reminders, memories, lang):
    title_map = {
        'Morning Assam Tea & Warm Porridge': 'reminder_tea_title',
        'Gentle Courtyard Walk & Fresh Marigold Care': 'reminder_walk_title',
        'Gentle Mind Games: Memory Match Flora': 'reminder_games_title',
        'Afternoon Chamomile Tea & Soothing Flute Music': 'reminder_flute_title',
        'Video Call with Daughter Sarah & Little Maya': 'reminder_call_title',
        'Evening Garden Sunset & Peaceful Chimes': 'reminder_sunset_title',
    }
    mem_map = {
        'Summers in St Ives, Cornwall': ('memory_stives_title', 'memory_stives_desc', 'memory_stives_loc'),
        'Morning Tea in Tezpur Garden': ('memory_tezpur_title', 'memory_tezpur_desc', 'memory_tezpur_loc'),
        "Maya's 7th Birthday Party": ('memory_birthday_title', 'memory_birthday_desc', 'memory_birthday_loc'),
        'Our Wedding Day in Wiltshire': ('memory_wedding_title', 'memory_wedding_desc', 'memory_wedding_loc'),
        'Traditional Weaving at the Village Fair': ('memory_sualkuchi_title', 'memory_sualkuchi_desc', 'memory_sualkuchi_loc'),
    }
    tag_map = {
        'all': 'all_memories',
        'family': 'family_holidays',
        'garden': 'garden_nature',
        'wedding': 'wedding_romance',
        'travel': 'travel_places',
    }
    if reminders:
        for r in reminders:
            key = title_map.get(r.title.strip())
            r.display_title = get_text(key, lang) if key else translate_dynamic_text(r.title, lang)

    if memories:
        for m in memories:
            m.display_tag = get_text(tag_map.get(m.tag, 'family_holidays'), lang)
            tup = mem_map.get(m.title.strip())
            if tup:
                m.display_title = get_text(tup[0], lang)
                m.display_description = get_text(tup[1], lang)
                m.display_location = get_text(tup[2], lang) if tup[2] else translate_dynamic_text(m.location, lang)
                m.display_period = translate_dynamic_text(m.period, lang)
                m.display_audio_label = translate_dynamic_text(m.audio_label, lang)
            else:
                m.display_title = translate_dynamic_text(m.title, lang)
                m.display_description = translate_dynamic_text(m.description, lang)
                m.display_location = translate_dynamic_text(m.location, lang)
                m.display_period = translate_dynamic_text(m.period, lang)
                m.display_audio_label = translate_dynamic_text(m.audio_label, lang)

def localize_game_sessions(sessions, lang):
    game_map = {
        'memory_match': 'game_memory_match_title',
        'sequence': 'game_sequence_title',
        'picture_recognition': 'game_picture_rec_title',
        'word_recall': 'game_word_recall_title',
        'gentle_garden': 'game_garden_title',
    }
    if sessions:
        for s in sessions:
            key = game_map.get(s.game_type)
            s.display_title = get_text(key, lang) if key else s.game_title

def ensure_demo_users():
    """Ensure Eleanor (elderly patient) and Sarah (caregiver) exist with demo credentials (mindbloom123)."""
    eleanor, _ = User.objects.get_or_create(username="eleanor", defaults={"first_name": "Eleanor", "last_name": "Vance"})
    if not eleanor.has_usable_password() or not eleanor.check_password("mindbloom123"):
        eleanor.set_password("mindbloom123")
        eleanor.save()
    if not hasattr(eleanor, 'profile'):
        UserProfile.objects.create(
            user=eleanor,
            role="elderly",
            preferred_language="en",
            companion_name="Eleanor Vance",
            caregiver_name="Sarah Vance (Daughter)",
            avatar_url="/static/images/stitch/img_a3312d477143.jpg",
            patient_code=generate_patient_code()
        )
    elif not eleanor.profile.patient_code:
        eleanor.profile.patient_code = generate_patient_code()
        eleanor.profile.save(update_fields=['patient_code'])

    sarah, _ = User.objects.get_or_create(username="sarah", defaults={"first_name": "Sarah", "last_name": "Vance"})
    if not sarah.has_usable_password() or not sarah.check_password("mindbloom123"):
        sarah.set_password("mindbloom123")
        sarah.save()
    if not hasattr(sarah, 'profile'):
        UserProfile.objects.create(
            user=sarah,
            role="caregiver",
            preferred_language="en",
            companion_name="Eleanor Vance",
            caregiver_name="Sarah Vance (Daughter)",
            avatar_url="/static/images/stitch/img_570dff029353.jpg",
            linked_patient=eleanor
        )
    elif not sarah.profile.linked_patient:
        sarah.profile.linked_patient = eleanor
        sarah.profile.save(update_fields=['linked_patient'])
    return eleanor, sarah

def seed_elderly_defaults(user):
    """Seed gentle default reminders and starter memories for an elderly user if they have none yet."""
    if not user or (hasattr(user, 'profile') and user.profile.role != 'elderly'):
        return
    if not Reminder.objects.filter(user=user).exists():
        default_reminders = [
            ("Morning Assam Tea & Warm Porridge", "8:30 AM", "tea", "local_cafe", False),
            ("Gentle Courtyard Walk & Fresh Marigold Care", "10:30 AM", "walk", "spa", False),
            ("Gentle Mind Games: Memory Match Flora", "11:45 AM", "wellness", "psychology", False),
            ("Afternoon Chamomile Tea & Soothing Flute Music", "3:00 PM", "tea", "local_cafe", True),
            ("Video Call with Family", "4:30 PM", "family", "call", False),
            ("Evening Garden Sunset & Peaceful Chimes", "6:15 PM", "music", "wb_twilight", True),
        ]
        for title, time_str, category, icon, is_completed in default_reminders:
            Reminder.objects.create(
                user=user,
                title=title,
                time_str=time_str,
                category=category,
                icon=icon,
                is_completed=is_completed,
            )
    if not Memory.objects.filter(user=user).exists():
        default_memories = [
            (
                "Morning Tea in the Verandah",
                "Spring 1986",
                "Tezpur, Assam",
                "Warm morning sunlight over the verandah with fresh Assam tea and blooming marigolds in the courtyard.",
                "/static/images/stitch/img_6d9f6639cbef.jpg",
                "family",
            ),
            (
                "Peaceful Seaside Walk",
                "Summer 1974",
                "St Ives, Cornwall",
                "A gentle afternoon stroll by the harbour listening to the waves and watching the fishing boats return.",
                "/static/images/stitch/img_3e85e15af82d.jpg",
                "travel",
            ),
            (
                "Traditional Weaving at the Village Fair",
                "Winter 1979",
                "Sualkuchi, Assam",
                "Vibrant handloom silk threads glistening in the afternoon sun while neighbours shared warm pithas and tea.",
                "/static/images/stitch/img_3f33aedd8b33.jpg",
                "garden",
            ),
        ]
        for title, period, location, description, image_url, tag in default_memories:
            Memory.objects.create(
                user=user,
                title=title,
                period=period,
                location=location,
                description=description,
                image_url=image_url,
                tag=tag,
                audio_label="Family audio note",
                audio_duration="1:15",
            )

def get_or_create_default_user():
    """Ensure Eleanor exists as default companion user for ease of evaluation"""
    eleanor, _ = ensure_demo_users()
    return eleanor

def get_active_user(request):
    """Return authenticated user or redirect to login for protected views."""
    if request.user.is_authenticated:
        return request.user
    return None

def home_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/home/')
    # Caregivers should use the caregiver dashboard, not the elderly home
    if hasattr(user, 'profile') and user.profile.role == 'caregiver':
        return redirect('caregiver')
    # Auto-generate patient_code for elderly users who don't have one yet
    if hasattr(user, 'profile') and user.profile.role == 'elderly' and not user.profile.patient_code:
        user.profile.patient_code = generate_patient_code()
        user.profile.save(update_fields=['patient_code'])
    # Ensure elderly users (including newly migrated or registered ones on Neon) have starter reminders & memories
    if hasattr(user, 'profile') and user.profile.role == 'elderly':
        seed_elderly_defaults(user)
    lang = get_current_lang(request)
    reminders = list(Reminder.objects.filter(user=user))
    pending_reminders = sum(1 for r in reminders if not r.is_completed)
    recent_memories = list(Memory.objects.filter(user=user)[:3])
    memories_count = Memory.objects.filter(user=user).count()

    localize_reminders_and_memories(reminders, recent_memories, lang)
    completed_reminders = [r for r in reminders if r.is_completed][:4]

    context = {
        'reminders': reminders,
        'completed_reminders': completed_reminders,
        'pending_reminders_count': pending_reminders,
        'recent_memories': recent_memories,
        'memories_count': memories_count,
    }
    return render(request, 'home.html', context)

def _is_caregiver(user):
    return user and hasattr(user, 'profile') and user.profile.role == 'caregiver'

def games_library_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/games/')
    if _is_caregiver(user):
        return redirect('caregiver')
    return render(request, 'games_library.html')

def memory_match_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/games/memory-match/')
    if _is_caregiver(user):
        return redirect('caregiver')
    return render(request, 'game_memory_match.html')

def sequence_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/games/sequence/')
    if _is_caregiver(user):
        return redirect('caregiver')
    return render(request, 'game_sequence.html')

def picture_recognition_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/games/picture-recognition/')
    if _is_caregiver(user):
        return redirect('caregiver')
    return render(request, 'game_picture_recognition.html')

def word_recall_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/games/word-recall/')
    if _is_caregiver(user):
        return redirect('caregiver')
    return render(request, 'game_word_recall.html')

def garden_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/games/garden/')
    if _is_caregiver(user):
        return redirect('caregiver')
    return render(request, 'game_garden.html')

def game_completion_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/games/completion/')
    if _is_caregiver(user):
        return redirect('caregiver')
    session_id = request.GET.get('session_id')
    game_name = request.GET.get('game', 'memory_match')

    session = None
    if session_id:
        try:
            session = GameSession.objects.get(id=int(session_id))
        except (GameSession.DoesNotExist, ValueError, TypeError):
            pass
    if not session:
        session = GameSession.objects.filter(user=user).first()

    context = {
        'session': session,
        'game_name': game_name,
    }
    return render(request, 'game_completion.html', context)

def memories_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/memories/')
    if _is_caregiver(user):
        return redirect('caregiver')
    lang = get_current_lang(request)
    active_tag = request.GET.get('tag', 'all')

    if active_tag and active_tag != 'all':
        memories = list(Memory.objects.filter(user=user, tag=active_tag))
    else:
        memories = list(Memory.objects.filter(user=user))

    localize_reminders_and_memories(None, memories, lang)
    all_count = Memory.objects.filter(user=user).count()
    # Received audio messages from caregiver (for elderly users) — show all messages
    received_messages = CaregiverMessage.objects.filter(patient=user).order_by('-created_at')

    context = {
        'memories': memories,
        'active_tag': active_tag,
        'all_count': all_count,
        'received_messages': received_messages,
    }
    return render(request, 'memories.html', context)

@require_POST
def add_memory_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/')
    title = request.POST.get('title', '').strip()
    period = request.POST.get('period', '').strip()
    location = request.POST.get('location', '').strip()
    description = request.POST.get('description', '').strip()
    tag = request.POST.get('tag', 'family')
    # Support uploaded photo OR a sample image URL
    uploaded_photo = request.FILES.get('photo')
    image_url = request.POST.get('image_url', '/static/images/stitch/img_6d9f6639cbef.jpg')

    # Build a friendly audio label using the caregiver's name if linked
    linked_cg = User.objects.filter(profile__linked_patient=user).first()
    cg_name = (linked_cg.first_name or linked_cg.username) if linked_cg else 'Your caregiver'

    if title and description:
        mem = Memory(
            user=user,
            title=title,
            period=period or 'Cherished Moment',
            location=location or 'Assam, India',
            description=description,
            tag=tag,
            image_url=image_url if not uploaded_photo else '',
            audio_label=f"{cg_name}'s family audio note",
            audio_duration='1:10'
        )
        if uploaded_photo:
            mem.image_file = uploaded_photo
        mem.save()
    return redirect('memories')

@require_POST
def send_audio_message_view(request):
    """Caregiver records and sends an audio message to their linked elderly patient."""
    user = get_active_user(request)
    if not user:
        return JsonResponse({'error': 'Not authenticated'}, status=403)
    if not _is_caregiver(user):
        return JsonResponse({'error': 'Only caregivers can send audio messages'}, status=403)

    patient = getattr(user.profile, 'linked_patient', None)
    if not patient:
        patient = User.objects.filter(profile__role='elderly').first()
    if not patient:
        return JsonResponse({'error': 'No linked patient found'}, status=400)

    audio_file = request.FILES.get('audio')
    label = request.POST.get('label', '').strip() or f"Audio from {user.first_name or user.username}"

    if audio_file:
        CaregiverMessage.objects.create(
            caregiver=user,
            patient=patient,
            label=label,
            audio_file=audio_file,
        )
        return JsonResponse({'success': True, 'message': 'Audio message sent!'})
    return JsonResponse({'error': 'No audio file received'}, status=400)

@require_POST
def delete_audio_message_view(request, message_id):
    """Delete an audio message. Allowed ONLY for caregivers."""
    user = get_active_user(request)
    if not user:
        return JsonResponse({'success': False, 'error': 'Not authenticated'}, status=401)
    if not _is_caregiver(user):
        return JsonResponse({'success': False, 'error': 'Only caregivers can delete audio messages'}, status=403)

    try:
        msg = CaregiverMessage.objects.get(id=message_id)
        target_patient = _get_caregiver_target_patient(user)
        if msg.caregiver != user and msg.patient != target_patient:
            return JsonResponse({'success': False, 'error': 'Permission denied'}, status=403)
        if msg.audio_file:
            try:
                msg.audio_file.delete(save=False)
            except Exception:
                pass
        msg.delete()
        return JsonResponse({'success': True, 'message': 'Audio message deleted successfully'})
    except CaregiverMessage.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Message not found'}, status=404)

def caregiver_view(request):
    user = get_active_user(request)
    if not user:
        return redirect('/?next=/caregiver/')
    if not _is_caregiver(user):
        return redirect('home')
    lang = get_current_lang(request)
    # For caregiver logs, use Sarah as the caregiver if logged-in user is elderly
    if hasattr(user, 'profile') and user.profile.role == 'caregiver':
        caregiver_user = user
        # Use the specifically linked patient; fall back to any elderly user
        patient_user = (user.profile.linked_patient
                        or User.objects.filter(profile__role='elderly').first()
                        or user)
    else:
        patient_user = user
        caregiver_user = User.objects.filter(username='sarah').first() or user

    if request.method == 'POST':
        mood = request.POST.get('mood', 'Bright & Peaceful')
        hydration = request.POST.get('hydration', 'Well Hydrated (4 of 5 cups)')
        notes = request.POST.get('notes', '')

        CaregiverLog.objects.create(
            caregiver=caregiver_user,
            patient=patient_user,
            mood=mood,
            hydration_status=hydration,
            notes=notes
        )
        return redirect('caregiver')

    game_sessions = list(GameSession.objects.filter(user=patient_user)[:10])
    localize_game_sessions(game_sessions, lang)
    for s in game_sessions:
        mins, secs = divmod(max(0, s.duration_seconds or 0), 60)
        s.duration_display = f"{mins}m {secs}s" if mins else f"{secs}s"

    caregiver_logs = list(CaregiverLog.objects.filter(patient=patient_user)[:5])
    
    mood_map = {
        'Bright & Peaceful (Sunny disposition)': 'mood_opt_bright',
        'Gentle & Content': 'mood_opt_gentle',
        'Quiet & Reflective': 'mood_opt_quiet',
        'Restful & Relaxed': 'mood_opt_restful',
    }
    for log in caregiver_logs:
        log.display_mood = get_text(mood_map.get(log.mood), lang) if log.mood in mood_map else log.mood

    latest_log = caregiver_logs[0] if caregiver_logs else None
    if latest_log:
        latest_log.display_hydration = latest_log.hydration_status or get_text('caregiver_hydration_default', lang)
    memories_count = Memory.objects.filter(user=patient_user).count()
    patient_memories = list(Memory.objects.filter(user=patient_user))
    if patient_memories:
        localize_reminders_and_memories(None, patient_memories, lang)
    latest_memory = patient_memories[0] if patient_memories else None

    patient_reminders = list(Reminder.objects.filter(user=patient_user))
    localize_reminders_and_memories(patient_reminders, None, lang)
    next_reminder = next((r for r in patient_reminders if not r.is_completed), None)

    # Real 7-day engagement trend from GameSession
    today = timezone.localdate()
    day_keys = ['days_monday', 'days_tuesday', 'days_wednesday', 'days_thursday', 'days_friday', 'days_saturday', 'days_sunday']
    start_7d = today - timezone.timedelta(days=6)
    prev_7d_start = start_7d - timezone.timedelta(days=7)

    sessions_14d = list(GameSession.objects.filter(user=patient_user, completed_at__date__gte=prev_7d_start))
    this_week_sessions = [s for s in sessions_14d if timezone.localtime(s.completed_at).date() >= start_7d]
    prev_week_sessions = [s for s in sessions_14d if timezone.localtime(s.completed_at).date() < start_7d]

    chart_days = []
    chart_scores = []
    chart_minutes = []
    for i in range(6, -1, -1):
        d = today - timezone.timedelta(days=i)
        day_label = d.strftime('%a, %b %d') if i > 0 else f"Today ({d.strftime('%a')})"
        chart_days.append(day_label)
        day_sess = [s for s in this_week_sessions if timezone.localtime(s.completed_at).date() == d]
        if day_sess:
            avg_s = round(sum(s.score for s in day_sess) / len(day_sess))
            mins_s = round(sum((s.duration_seconds or 60) for s in day_sess) / 60, 1)
        else:
            avg_s = 0
            mins_s = 0
        chart_scores.append(avg_s)
        chart_minutes.append(mins_s)

    # Cognitive Domain Breakdown across all patient sessions
    all_patient_sessions = list(GameSession.objects.filter(user=patient_user))
    domain_defs = [
        ('Visual & Spatial Recall', ('memory_match', 'gentle_garden'), 'spa'),
        ('Short-Term Working Memory', ('sequence',), 'notifications_active'),
        ('Familiar Recognition', ('picture_recognition',), 'yard'),
        ('Language & Verbal Recall', ('word_recall',), 'auto_stories'),
    ]
    domain_stats = []
    for label, types, icon in domain_defs:
        matched = [s for s in all_patient_sessions if s.game_type in types]
        avg_score = round(sum(s.score for s in matched) / len(matched)) if matched else 0
        domain_stats.append({
            'label': label,
            'icon': icon,
            'count': len(matched),
            'avg_score': avg_score,
        })

    # Gentle Weekly Insight summary
    p_name = (patient_user.first_name or patient_user.username).split()[0] if patient_user else 'Patient'
    diff = len(this_week_sessions) - len(prev_week_sessions)
    if len(this_week_sessions) == 0:
        weekly_insight = f"No cognitive activities logged for {p_name} yet this week — a gentle Memory Match or Garden session is a great way to start."
    elif diff > 0:
        weekly_insight = f"{p_name} completed {len(this_week_sessions)} gentle sessions this week ({diff} more than last week) with steady engagement."
    elif diff == 0:
        weekly_insight = f"{p_name} maintained a steady rhythm of {len(this_week_sessions)} gentle sessions this week."
    else:
        weekly_insight = f"{p_name} completed {len(this_week_sessions)} sessions this week. Consider sharing a warm voice note or playing a short game together."

    sent_messages = CaregiverMessage.objects.filter(caregiver=user).order_by('-created_at') if _is_caregiver(user) else []
    is_linked = bool(getattr(getattr(user, 'profile', None), 'linked_patient', None)) if _is_caregiver(user) else True
    companion_phone = getattr(getattr(patient_user, 'profile', None), 'companion_phone', '') or '5550192'

    context = {
        'game_sessions': game_sessions,
        'caregiver_logs': caregiver_logs,
        'latest_log': latest_log,
        'memories_count': memories_count,
        'patient_memories': patient_memories,
        'latest_memory': latest_memory,
        'patient_reminders': patient_reminders,
        'next_reminder': next_reminder,
        'chart_days_json': json.dumps(chart_days, ensure_ascii=False),
        'chart_scores_json': json.dumps(chart_scores),
        'chart_minutes_json': json.dumps(chart_minutes),
        'domain_stats': domain_stats,
        'weekly_insight': weekly_insight,
        'patient_user': patient_user,
        'patient_name': p_name,
        'caregiver_display_name': (user.first_name or user.username).split()[0] if _is_caregiver(user) else '',
        'sent_messages': sent_messages,
        'is_linked': is_linked,
        'companion_phone': companion_phone,
    }
    return render(request, 'caregiver.html', context)

def _get_caregiver_target_patient(user):
    if not _is_caregiver(user):
        return None
    return user.profile.linked_patient or User.objects.filter(profile__role='elderly').first()

@require_POST
def caregiver_add_reminder_view(request):
    user = get_active_user(request)
    if not user or not _is_caregiver(user):
        return redirect('caregiver')
    patient = _get_caregiver_target_patient(user)
    if not patient:
        return redirect('caregiver')
    title = request.POST.get('title', '').strip()
    time_str = request.POST.get('time_str', '').strip() or '3:00 PM'
    category = request.POST.get('category', 'tea').strip()
    icon_map = {
        'tea': 'local_cafe',
        'walk': 'spa',
        'family': 'call',
        'wellness': 'psychology',
        'music': 'music_note',
    }
    if title:
        Reminder.objects.create(
            user=patient,
            title=title,
            time_str=time_str,
            category=category,
            icon=icon_map.get(category, 'schedule'),
        )
    return redirect('caregiver')

@require_POST
def caregiver_delete_reminder_view(request, reminder_id):
    user = get_active_user(request)
    if not user or not _is_caregiver(user):
        return redirect('caregiver')
    patient = _get_caregiver_target_patient(user)
    if patient:
        Reminder.objects.filter(id=reminder_id, user=patient).delete()
    return redirect('caregiver')

@require_POST
def caregiver_add_memory_view(request):
    user = get_active_user(request)
    if not user or not _is_caregiver(user):
        return redirect('caregiver')
    patient = _get_caregiver_target_patient(user)
    if not patient:
        return redirect('caregiver')
    title = request.POST.get('title', '').strip()
    period = request.POST.get('period', '').strip() or 'Cherished Moment'
    location = request.POST.get('location', '').strip() or 'Home'
    description = request.POST.get('description', '').strip()
    tag = request.POST.get('tag', 'family')
    uploaded_photo = request.FILES.get('photo')
    image_url = request.POST.get('image_url', '/static/images/stitch/img_6d9f6639cbef.jpg')
    cg_name = (user.first_name or user.username).split()[0]

    if title and description:
        mem = Memory(
            user=patient,
            title=title,
            period=period,
            location=location,
            description=description,
            tag=tag,
            image_url=image_url if not uploaded_photo else '',
            audio_label=f"{cg_name}'s family note",
            audio_duration="1:10",
        )
        if uploaded_photo:
            mem.image_file = uploaded_photo
        mem.save()
    return redirect('caregiver')

@require_POST
def delete_memory_view(request, memory_id):
    """Delete a photo memory. Allowed ONLY for the linked caregiver."""
    user = get_active_user(request)
    if not user:
        return JsonResponse({'success': False, 'error': 'Not authenticated'}, status=401)
    if not _is_caregiver(user):
        return JsonResponse({'success': False, 'error': 'Only caregivers can delete photo memories'}, status=403)
    try:
        mem = Memory.objects.get(id=memory_id)
        target_patient = _get_caregiver_target_patient(user)
        if target_patient != mem.user:
            return JsonResponse({'success': False, 'error': 'Permission denied'}, status=403)
        if mem.image_file:
            try:
                mem.image_file.delete(save=False)
            except Exception:
                pass
        mem.delete()
        return JsonResponse({'success': True, 'message': 'Memory deleted successfully'})
    except Memory.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Memory not found'}, status=404)

@require_POST
def caregiver_link_patient_view(request):
    user = get_active_user(request)
    if not user or not _is_caregiver(user):
        return redirect('caregiver')
    code = request.POST.get('patient_code', '').strip().upper()
    if code:
        patient_profile = UserProfile.objects.filter(patient_code=code, role='elderly').first()
        if patient_profile:
            user.profile.linked_patient = patient_profile.user
            user.profile.save(update_fields=['linked_patient'])
    return redirect('caregiver')

@require_POST
def caregiver_update_phone_view(request):
    user = get_active_user(request)
    if not user or not _is_caregiver(user):
        return redirect('caregiver')
    patient = _get_caregiver_target_patient(user)
    phone = request.POST.get('companion_phone', '').strip()
    if patient and hasattr(patient, 'profile') and phone:
        patient.profile.companion_phone = phone
        patient.profile.save(update_fields=['companion_phone'])
    return redirect('caregiver')

# ==========================================
# API ENDPOINTS
# ==========================================

@require_POST
def save_game_api(request):
    try:
        data = json.loads(request.body)
        user = get_active_user(request)
        if not user:
            return JsonResponse({'success': False, 'error': 'Not authenticated'}, status=401)

        session = GameSession.objects.create(
            user=user,
            game_type=data.get('game_type', 'memory_match'),
            game_title=data.get('game_title', 'Cognitive Mind Game'),
            score=data.get('score', 100),
            moves=data.get('moves', 0),
            mistakes=data.get('mistakes', 0),
            pairs_found=data.get('pairs_found', 0),
            duration_seconds=data.get('duration_seconds', 60),
            stars=data.get('stars', 3),
            notes=data.get('notes', '')
        )
        return JsonResponse({'success': True, 'session_id': session.id})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)

@require_POST
def toggle_reminder_api(request, reminder_id):
    try:
        user = get_active_user(request)
        if not user:
            return JsonResponse({'success': False, 'error': 'Not authenticated'}, status=401)
        reminder = get_object_or_404(Reminder, id=reminder_id, user=user)
        reminder.is_completed = not reminder.is_completed
        reminder.save()
        return JsonResponse({'success': True, 'is_completed': reminder.is_completed})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)

def set_language_api(request):
    lang = request.GET.get('lang') or request.POST.get('lang') or 'en'
    valid_codes = [c[0] for c in SUPPORTED_LANGUAGES]
    if lang not in valid_codes:
        lang = 'en'

    request.session['language'] = lang

    if request.user.is_authenticated and hasattr(request.user, 'profile'):
        request.user.profile.preferred_language = lang
        request.user.profile.save()

    next_url = request.GET.get('next') or request.POST.get('next') or '/'
    return redirect(next_url)

def switch_profile_view(request, role):
    eleanor, sarah = ensure_demo_users()
    if role == 'sarah':
        login(request, sarah)
        if hasattr(sarah, 'profile'):
            request.session['language'] = sarah.profile.preferred_language
        return redirect('caregiver')
    else:
        login(request, eleanor)
        if hasattr(eleanor, 'profile'):
            request.session['language'] = eleanor.profile.preferred_language
        return redirect('home')

def login_view(request):
    lang = get_current_lang(request)
    error = None

    if request.user.is_authenticated and request.method == 'GET':
        if hasattr(request.user, 'profile') and request.user.profile.role == 'caregiver':
            return redirect('caregiver')
        return redirect('home')

    if request.method == 'POST':
        demo_user = request.POST.get('demo_user')
        if demo_user:
            eleanor, sarah = ensure_demo_users()
            target_user = sarah if demo_user == 'sarah' else eleanor
            login(request, target_user)
            if hasattr(target_user, 'profile'):
                request.session['language'] = target_user.profile.preferred_language
            next_url = request.GET.get('next')
            if next_url:
                return redirect(next_url)
            return redirect('caregiver' if demo_user == 'sarah' else 'home')

        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()

        ensure_demo_users()
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            if hasattr(user, 'profile'):
                request.session['language'] = user.profile.preferred_language
                next_url = request.GET.get('next')
                if next_url:
                    return redirect(next_url)
                if user.profile.role == 'caregiver':
                    return redirect('caregiver')
            return redirect(request.GET.get('next') or 'home')
        else:
            error = get_text('login_error_invalid', lang)

    return render(request, 'login.html', {'error': error})

def register_view(request):
    lang = get_current_lang(request)
    error = None

    if request.user.is_authenticated and request.method == 'GET':
        if hasattr(request.user, 'profile') and request.user.profile.role == 'caregiver':
            return redirect('caregiver')
        return redirect('home')

    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        username = request.POST.get('username', '').strip()
        role = request.POST.get('role', 'elderly').strip()
        preferred_lang = request.POST.get('preferred_language', lang).strip()
        password = request.POST.get('password', '').strip()
        confirm_password = request.POST.get('confirm_password', '').strip()
        patient_code_input = request.POST.get('patient_code', '').strip().upper()

        if not username or not password:
            error = get_text('login_error_invalid', lang)
        elif password != confirm_password:
            error = get_text('register_error_password_match', lang)
        elif User.objects.filter(username=username).exists():
            error = get_text('register_error_user_exists', lang)
        elif role == 'caregiver' and patient_code_input and not UserProfile.objects.filter(patient_code=patient_code_input, role='elderly').exists():
            error = get_text('register_error_invalid_code', lang)
        else:
            user = User.objects.create_user(username=username, password=password, first_name=full_name)
            avatar = "/static/images/stitch/img_570dff029353.jpg" if role == 'caregiver' else "/static/images/stitch/img_a3312d477143.jpg"

            linked_patient = None
            new_patient_code = ''
            if role == 'elderly':
                new_patient_code = generate_patient_code()
            elif role == 'caregiver' and patient_code_input:
                patient_profile = UserProfile.objects.filter(patient_code=patient_code_input, role='elderly').first()
                if patient_profile:
                    linked_patient = patient_profile.user

            UserProfile.objects.create(
                user=user,
                role=role,
                preferred_language=preferred_lang,
                companion_name=full_name or username,
                caregiver_name="Family Caregiver" if role == 'elderly' else full_name,
                avatar_url=avatar,
                patient_code=new_patient_code,
                linked_patient=linked_patient
            )
            if role == 'elderly':
                seed_elderly_defaults(user)
            login(request, user)
            request.session['language'] = preferred_lang
            if role == 'caregiver':
                return redirect('caregiver')
            return redirect('home')

    return render(request, 'register.html', {'error': error})

def logout_view(request):
    logout(request)
    return redirect('login')

def db_version(request):
    """Test endpoint to verify database connection (Neon PostgreSQL or SQLite)."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT version();")
            version = cursor.fetchone()[0]
        return JsonResponse({"version": version, "database": connection.vendor})
    except Exception as e:
        return JsonResponse({"error": str(e), "database": connection.vendor}, status=500)

def tts_audio_api(request):
    """Generate MP3 speech audio in the selected language using keyless Google TTS."""
    text = (request.GET.get('text') or '').strip()
    lang = (request.GET.get('lang') or 'en').strip().lower()
    if not text:
        return HttpResponse(status=400)

    tts_lang_map = {
        'en': 'en',
        'as': 'bn',
        'mni': 'bn',
        'ne': 'ne',
        'bodo': 'hi',
        'brx': 'hi',
        'kha': 'en',
        'garo': 'en',
        'grt': 'en',
        'miz': 'en',
        'lus': 'en',
        'kok': 'en',
        'trp': 'en',
    }
    tl = tts_lang_map.get(lang, 'en')

    # Split into chunks <= 180 chars so Google TTS accepts longer memory descriptions
    words = text.split()
    chunks = []
    curr = ''
    for w in words:
        if len(curr) + len(w) + 1 <= 180:
            curr = f"{curr} {w}".strip()
        else:
            if curr:
                chunks.append(curr)
            curr = w[:180]
    if curr:
        chunks.append(curr)

    audio_bytes = bytearray()
    for chunk in chunks[:6]:
        try:
            url = f"https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl={urllib.parse.quote(tl)}&q={urllib.parse.quote(chunk)}"
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=5) as resp:
                audio_bytes.extend(resp.read())
        except Exception:
            break

    if not audio_bytes:
        return HttpResponse(status=502)
    return HttpResponse(bytes(audio_bytes), content_type='audio/mpeg')
