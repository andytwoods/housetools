from django.urls import path

from . import views

urlpatterns = [
    path("", views.panel, name="tv-panel"),
    path("next/", views.next_message, name="tv-next"),
    path("result/", views.result, name="tv-result"),
]
