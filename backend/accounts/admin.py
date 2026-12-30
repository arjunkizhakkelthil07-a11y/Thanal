from django.contrib import admin
from .models import (
    AuditLog,
    CoordinatorProfile,
    EmployerProfile,
    FamilySeniorLink,
    Notification,
    OtpCode,
    SeniorProfile,
    SessionToken,
    StudentProfile,
    User,
)

admin.site.register(User)
admin.site.register(SeniorProfile)
admin.site.register(FamilySeniorLink)
admin.site.register(CoordinatorProfile)
admin.site.register(StudentProfile)
admin.site.register(EmployerProfile)
admin.site.register(Notification)
admin.site.register(AuditLog)
admin.site.register(SessionToken)
admin.site.register(OtpCode)
