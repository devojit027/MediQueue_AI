from .models import Department


def site_departments(request):
    """Departments listed in the footer on every page."""
    return {'footer_departments': Department.objects.filter(is_active=True)[:5]}
