"""
Authentication views written as simple function-based views, so every step
(authenticate -> login -> session) is visible and easy to explain.
"""

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import LoginForm


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")

    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            # 1. authenticate() checks the username and hashed password
            user = authenticate(
                request,
                username=form.cleaned_data["username"],
                password=form.cleaned_data["password"],
            )
            if user is not None:
                # 2. login() stores the user's id in the session
                login(request, user)

                # 3. Session examples: store our own values in the session
                request.session["login_time"] = timezone.now().strftime("%d %b %Y, %I:%M %p")
                if not form.cleaned_data["remember_me"]:
                    request.session.set_expiry(0)   # expire when the browser closes

                messages.success(request, f"Welcome, {user.get_full_name() or user.username}.")

                # Go back to the page the user originally wanted, if it is safe
                next_url = request.GET.get("next")
                if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                    return redirect(next_url)
                return redirect("dashboard:home")

            messages.error(request, "Incorrect username or password. Check both and try again.")
    else:
        form = LoginForm()

    return render(request, "accounts/login.html", {"form": form})


@require_POST   # logging out changes state, so it must be a POST request (protected by CSRF)
def logout_view(request):
    logout(request)   # deletes the session data
    messages.info(request, "You have signed out.")
    return redirect("accounts:login")


@login_required
def profile_view(request):
    user = request.user
    context = {
        "groups": user.groups.all(),
        "login_time": request.session.get("login_time"),
        "session_expiry": request.session.get_expiry_date(),
        "can": {
            "Add and edit projects": user.has_perm("projects.change_project"),
            "Delete projects": user.has_perm("projects.delete_project"),
            "Record expenditure": user.has_perm("finance.add_expenditure"),
            "Delete expenditure": user.has_perm("finance.delete_expenditure"),
            "Update progress": user.has_perm("projects.add_progressupdate"),
            "Run anomaly detection": user.has_perm("anomalies.run_detection"),
            "Mark anomalies reviewed": user.has_perm("anomalies.review_anomaly"),
            "Resolve anomalies": user.has_perm("anomalies.resolve_anomaly"),
            "Open the admin panel": user.is_staff,
        },
    }
    return render(request, "accounts/profile.html", context)
