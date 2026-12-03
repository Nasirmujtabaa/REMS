from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render

from core.utils import log_activity

from .forms import LoginForm, ProfileForm, RegisterForm, UserUpdateForm


class EstateLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="accounts.backends.EmailOrUsernameBackend")
        log_activity(request, "register", f"New {user.role} account: {user.username}", user=user)
        messages.success(request, f"Welcome to EstateFlow, {user.display_name}!")
        return redirect("dashboard:home")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    user_form = UserUpdateForm(request.POST or None, instance=request.user, prefix="u")
    profile_form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user.profile, prefix="p")
    if request.method == "POST" and user_form.is_valid() and profile_form.is_valid():
        user_form.save()
        profile_form.save()
        messages.success(request, "Your profile has been updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"user_form": user_form, "profile_form": profile_form})
