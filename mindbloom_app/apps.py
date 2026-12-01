from django.apps import AppConfig

class MindbloomAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'mindbloom_app'
    verbose_name = 'MindBloom Cognitive Platform'

    def ready(self):
        """Connect post_migrate signal to provision demo accounts after DB is ready."""
        from django.db.models.signals import post_migrate
        from django.apps import apps

        def provision_demo_users(sender, **kwargs):
            try:
                from .views import ensure_demo_users
                ensure_demo_users()
            except Exception:
                pass

        post_migrate.connect(provision_demo_users, sender=self)
