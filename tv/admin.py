from django.contrib import admin

from tv.models import TvMessage


@admin.register(TvMessage)
class TvMessageAdmin(admin.ModelAdmin):
    list_display = ("text", "mode", "created", "claimed", "result")
    readonly_fields = ("created", "claimed", "result")
