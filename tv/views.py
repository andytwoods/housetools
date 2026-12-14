from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from tv.models import TvMessage

# A message nobody collected in this long is dropped rather than shown late:
# "dinner's ready" an hour after dinner is worse than nothing.
MAX_AGE = timedelta(minutes=10)


def _relay_ok(request):
    expected = settings.TV_RELAY_TOKEN
    supplied = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    return bool(expected) and constant_time_compare(supplied, expected)


def _panel(request, note=""):
    recent = TvMessage.objects.all()[:5]
    return render(request, "tv/_panel.html",
                  {"modes": TvMessage.MODES, "recent": recent, "note": note})


@login_required
@require_POST
def panel(request):
    """The home-page block: on load it renders the form, on submit it queues."""
    if request.POST.get("first", "false") == "true":
        return _panel(request)
    text = " ".join(request.POST.get("text", "").split())[:300]
    mode = request.POST.get("mode", TvMessage.TOAST)
    if mode not in dict(TvMessage.MODES):
        mode = TvMessage.TOAST
    if not text:
        return _panel(request, note="Type a message.")
    TvMessage.objects.create(text=text, mode=mode, chime=bool(request.POST.get("chime")),
                             created_by=request.user)
    return _panel(request, note="Queued. It shows within a few seconds if the TV is on.")


@csrf_exempt
@require_POST
def next_message(request):
    """Relay: claim the oldest fresh unclaimed message, or none."""
    if not _relay_ok(request):
        return JsonResponse({"ok": False, "error": "bad token"}, status=403)
    now = timezone.now()
    with transaction.atomic():
        stale = TvMessage.objects.filter(claimed__isnull=True, created__lt=now - MAX_AGE)
        stale.update(claimed=now, result="dropped: not collected in 10 min")
        msg = (TvMessage.objects.select_for_update(skip_locked=True)
               .filter(claimed__isnull=True).order_by("created").first())
        if msg is None:
            return JsonResponse({"ok": True, "message": None})
        msg.claimed = now
        msg.save(update_fields=["claimed"])
    return JsonResponse({"ok": True, "message": {"id": msg.id, "text": msg.text, "mode": msg.mode,
                                                 "chime": msg.chime}})


@csrf_exempt
@require_POST
def result(request):
    """Relay: report what the TV said."""
    if not _relay_ok(request):
        return JsonResponse({"ok": False, "error": "bad token"}, status=403)
    updated = TvMessage.objects.filter(id=request.POST.get("id") or 0).update(
        result=request.POST.get("result", "")[:100])
    return JsonResponse({"ok": bool(updated)})
