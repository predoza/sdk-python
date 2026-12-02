from django.urls import path

from predoza.django import views

app_name = "predoza"

urlpatterns = [
    path("predoza/handoff", views.handoff, name="handoff"),
]
