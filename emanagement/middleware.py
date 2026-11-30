"""Request-level middleware for the eManagement project."""
from django.shortcuts import redirect

from tenants.models import set_tenant_context, clear_tenant_context


# URL prefixes/accounts that never require an authenticated session.
LOGIN_EXEMPT_PATHS = (
    '/users/login/',
    '/users/signup/',
    '/static/',
    '/media/',
    '/digi02/',  # Django admin enforces its own authentication
)


class RequireLoginMiddleware:
    """Require a logged-in user for every page that is not public.

    This is a safety net on top of the per-view ``@login_required``
    decorators: even if a view forgets the decorator, anonymous visitors
    are bounced to the login page instead of reaching business data.

    It also activates the tenant context, so every database query made
    while handling the request is automatically restricted to the
    signed-in user's business (see tenants.models.TenantManager).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Activate the tenant context for every request. Anonymous and
        # non-superuser requests without a tenant get a deny-all context.
        if request.user.is_authenticated:
            # Superusers have no tenant and may see all businesses.
            set_tenant_context(getattr(request.user, 'tenant', None),
                               is_superuser=request.user.is_superuser)
        else:
            set_tenant_context(None, is_superuser=False)
        try:
            if not request.user.is_authenticated:
                path = request.path
                if not any(path == p or path.startswith(p) for p in LOGIN_EXEMPT_PATHS):
                    return redirect('/users/login/?next=' + path)
            return self.get_response(request)
        finally:
            clear_tenant_context()
