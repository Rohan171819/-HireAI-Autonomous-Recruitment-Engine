# accounts/urls.py
from django.urls import path
from .views import SignupView, home_view, about_view

app_name = "accounts"

urlpatterns = [
    # Signup (custom, allauth-based)
    path(
        "signup/",
        SignupView.as_view(),
        name="signup",
    ),
    # Home/landing (also used as auth redirect)
    path(
        "",
        home_view,
        name="home",
    ),
    # About page
    path(
        "about/",
        about_view,
        name="about",
    ),
]