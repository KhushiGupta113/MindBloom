import json
from .translations import SUPPORTED_LANGUAGES, get_all_translations, get_text
from .models import UserProfile

def mindbloom_context(request):
    # Determine language from session or query param
    lang = request.session.get('language')
    if not lang:
        if request.user.is_authenticated and hasattr(request.user, 'profile'):
            lang = request.user.profile.preferred_language
        else:
            lang = 'en'

    # Current language tuple (code, full_label, native_name)
    current_lang_info = next((item for item in SUPPORTED_LANGUAGES if item[0] == lang), SUPPORTED_LANGUAGES[0])

    # Translation dictionary for current language (copy so per-request personalization is safe)
    t_dict = dict(get_all_translations(lang))

    # Current profile
    profile = None
    if request.user.is_authenticated and hasattr(request.user, 'profile'):
        profile = request.user.profile

    # Dynamic patient name personalization across all 9 NER languages
    active_patient_name = 'Eleanor'
    active_caregiver_name = 'Caregiver'
    if request.user.is_authenticated and profile:
        if profile.role == 'elderly':
            raw_name = (request.user.first_name or profile.companion_name or request.user.username or 'Friend').strip()
            active_patient_name = raw_name.split()[0] if raw_name else 'Friend'
            # Show linked caregiver name on elderly's home page
            from django.contrib.auth.models import User as AuthUser
            linked_cg = AuthUser.objects.filter(profile__linked_patient=request.user).first()
            if linked_cg:
                raw_cg = (linked_cg.first_name or linked_cg.username or 'Caregiver').strip()
                active_caregiver_name = raw_cg.split()[0] if raw_cg else 'Caregiver'
        elif profile.role == 'caregiver':
            raw_cg = (request.user.first_name or request.user.username or 'Caregiver').strip()
            active_caregiver_name = raw_cg.split()[0] if raw_cg else 'Caregiver'
            # Use linked patient, else fall back to any elderly user
            from django.contrib.auth.models import User as AuthUser
            patient = profile.linked_patient or AuthUser.objects.filter(profile__role='elderly').first()
            if patient:
                raw = (patient.first_name or getattr(getattr(patient, 'profile', None), 'companion_name', '') or 'Patient').strip()
                active_patient_name = raw.split()[0] if raw else 'Patient'
            else:
                active_patient_name = 'Patient'

    if active_patient_name.lower() != 'eleanor':
        skip_keys = {'demo_eleanor_btn', 'full_name_placeholder'}
        eleanor_variants = ('Eleanor', 'এলিনৰ', 'एलिनर', 'এলিনর', 'एलेनोर')
        for key, val in list(t_dict.items()):
            if key in skip_keys or not isinstance(val, str):
                continue
            updated = val
            for variant in eleanor_variants:
                if variant in updated:
                    updated = updated.replace(variant, active_patient_name)
            t_dict[key] = updated

    return {
        'LANG': lang,
        'LANG_CODE': lang,
        'LANG_DISPLAY': current_lang_info[1],
        'CURRENT_LANG_NATIVE': current_lang_info[2],
        'SUPPORTED_LANGUAGES': SUPPORTED_LANGUAGES,
        'T': t_dict,
        'T_JSON': json.dumps(t_dict, ensure_ascii=False),
        'CURRENT_PROFILE': profile,
        'ACTIVE_PATIENT_NAME': active_patient_name,
        'ACTIVE_CAREGIVER_NAME': active_caregiver_name,
    }

