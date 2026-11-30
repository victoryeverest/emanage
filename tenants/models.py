from django.db import models
from django.utils.text import slugify
from threading import local

# ----------------------------------------------------------------------------
# Request-scoped tenant context
#
# The middleware sets the current tenant for every request. Model managers
# (TenantManager) read it back so every query is automatically limited to the
# signed-in user's business - a view cannot forget to filter by tenant.
# ----------------------------------------------------------------------------

_tenant_context = local()


class TenantContext:
    """Immutable per-request context: (tenant, is_superuser)."""

    def __init__(self, tenant, is_superuser=False):
        self.tenant = tenant
        self.is_superuser = bool(is_superuser)


def set_tenant_context(tenant, is_superuser=False):
    _tenant_context.value = TenantContext(tenant, is_superuser)


def get_tenant_context():
    return getattr(_tenant_context, 'value', None)


def clear_tenant_context():
    if hasattr(_tenant_context, 'value'):
        del _tenant_context.value


def current_tenant():
    ctx = get_tenant_context()
    return ctx.tenant if ctx else None


class TenantManager(models.Manager):
    """Manager that restricts every query to the current tenant.

    * A tenant user only ever sees rows belonging to their business.
    * A superuser (no tenant) sees everything, for administration.
    * Outside a request (management commands, shell), no context is set and
      all rows are visible so tooling keeps working.
    """

    def get_queryset(self):
        qs = super().get_queryset()
        ctx = get_tenant_context()
        if ctx is None:
            return qs
        if ctx.tenant is not None:
            return qs.filter(tenant=ctx.tenant)
        if ctx.is_superuser:
            return qs
        return qs.none()


class Tenant(models.Model):
    """A tenant is one independent business (e.g. one restaurant).

    Every business record in the system belongs to exactly one tenant, so
    data belonging to different businesses can never mix.
    """

    name = models.CharField(max_length=120, unique=True, help_text='Business name')
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'tenants_tenant'
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or 'business'
            slug = base
            n = 1
            # Ensure slug uniqueness without racing on the unique constraint.
            while Tenant.objects.filter(slug=slug).exists():
                n += 1
                slug = f'{base}-{n}'
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name
