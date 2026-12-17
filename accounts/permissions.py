from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.contrib import messages
from .models import CustomUser


def _audit_rbac_denial(request, required_role: str):
    """Safely logs unauthorized role escalation attempts to SecurityAuditLog (#21)."""
    try:
        from core.audit import AuditService
        from core.models import SecurityAuditLog
        AuditService.log(
            'RBAC_PERMISSION_DENIED',
            actor=getattr(request, 'user', None),
            request=request,
            target_type='Route',
            target_id=getattr(request, 'path', '')[:100],
            metadata={
                'required_role': required_role,
                'actual_role': getattr(getattr(request, 'user', None), 'role', 'anonymous'),
            },
            status=SecurityAuditLog.Status.DENIED,
        )
    except Exception:
        pass


def student_required(view_func):
    """Decorator ensuring current user is an authenticated student. Verification is globally disabled."""
    @wraps(view_func)
    @login_required(login_url='accounts:login')
    def _wrapped_view(request, *args, **kwargs):
        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)

        if request.user.role == CustomUser.Role.STUDENT:
            return view_func(request, *args, **kwargs)

        _audit_rbac_denial(request, 'STUDENT')
        messages.error(request, "Access restricted to student accounts.")
        return redirect('core:dashboard_router')
    return _wrapped_view


def trainer_required(view_func):
    """Decorator ensuring current user is an authorized trainer or admin."""
    @wraps(view_func)
    @login_required(login_url='accounts:trainer_login')
    def _wrapped_view(request, *args, **kwargs):
        if request.user.role in [CustomUser.Role.TRAINER, CustomUser.Role.ADMIN] or request.user.is_superuser:
            return view_func(request, *args, **kwargs)
        _audit_rbac_denial(request, 'TRAINER')
        messages.error(request, "Access restricted to authorized trainers.")
        return redirect('core:dashboard_router')
    return _wrapped_view


def admin_required(view_func):
    """Decorator ensuring user is a system administrator."""
    @wraps(view_func)
    @login_required(login_url='accounts:login')
    def _wrapped_view(request, *args, **kwargs):
        if request.user.role == CustomUser.Role.ADMIN or request.user.is_superuser:
            return view_func(request, *args, **kwargs)
        _audit_rbac_denial(request, 'ADMIN')
        messages.error(request, "Access restricted to administrators.")
        return redirect('core:dashboard_router')
    return _wrapped_view
