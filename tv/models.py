from django.conf import settings
from django.db import models


class TvMessage(models.Model):
    """A message waiting for, or already shown on, the LG TV.

    The TV is only reachable from the house, so nothing here talks to it. The
    relay on the home server claims messages from /tv/next/ and reports back
    through /tv/result/ (relay/tv_relay.py).
    """

    TOAST = "toast"
    ALERT = "alert"
    PAUSE = "pause"
    MODES = [(TOAST, "Pop-up in the corner"), (ALERT, "Full-screen, with OK"),
             (PAUSE, "Pause the programme, full-screen, Resume")]

    text = models.CharField(max_length=300)
    mode = models.CharField(max_length=5, choices=MODES, default=TOAST)
    chime = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL)
    claimed = models.DateTimeField(null=True, blank=True)
    result = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"{self.mode}: {self.text[:40]}"

    @property
    def status(self):
        if self.result:
            return self.result
        return "sent to the house" if self.claimed else "waiting"
