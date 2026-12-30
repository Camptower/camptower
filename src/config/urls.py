from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path, re_path

from billing import branding
from billing.forms import EmailOrUsernameAuthenticationForm
from billing.views import FirstLaunchLoginView
from config.views import healthcheck, page_not_found, platform_icon

handler403 = "config.views.access_denied"
handler404 = "config.views.page_not_found"

urlpatterns = [
    re_path(
        r"^branding/(?P<digest>[0-9a-f]{64})/(?P<variant>192|512|maskable)\.png$", branding.icon, name="branding-icon"
    ),
    path("healthz/", healthcheck, name="healthcheck"),
    path("apple-touch-icon.png", platform_icon, name="apple-touch-icon"),
    path("apple-touch-icon-precomposed.png", platform_icon, name="apple-touch-icon-precomposed"),
    path("favicon.ico", platform_icon, {"tab_icon": True}, name="favicon"),
    path("admin/", admin.site.urls),
    path(
        "login/",
        FirstLaunchLoginView.as_view(
            authentication_form=EmailOrUsernameAuthenticationForm,
            template_name="registration/login.html",
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("billing.urls")),
]

urlpatterns += [re_path(r"^.*$", page_not_found, name="page-not-found")]
