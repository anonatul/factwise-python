from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def health(request):
    """Small liveness endpoint used to verify the Django wiring."""
    return JsonResponse({"status": "ok"})
