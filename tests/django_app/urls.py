from django.http import HttpResponse
from django.shortcuts import render
from django.urls import include, path

urlpatterns = [
    path("", include("predoza.django.urls")),
    path("game", lambda request: render(request, "game.html", {"title": "{{ 7 }}"})),
    path("hub", lambda request: render(request, "hub.html")),
    path("accounts/login/", lambda request: HttpResponse(), name="login"),
]
