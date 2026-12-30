from django.urls import path
from .views import (
    AdminModerateJobView,
    AdminVerifyPayoutMethodView,
    ApplicationActionView,
    JobAcceptView,
    JobListCreateView,
    JobRateView,
    JobWithdrawView,
    MyApplicationsView,
    RazorpayXWebhookView,
    StudentPayoutMethodDetailView,
    StudentPayoutMethodListCreateView,
    StudentPayoutMethodVerifyView,
)

urlpatterns = [
    path("jobs", JobListCreateView.as_view()),
    path("jobs/my-applications", MyApplicationsView.as_view()),
    path("jobs/<int:job_id>/accept", JobAcceptView.as_view()),
    path("jobs/<int:job_id>/withdraw", JobWithdrawView.as_view()),
    path("jobs/<int:job_id>/rate", JobRateView.as_view()),
    path("applications/<int:app_id>/action", ApplicationActionView.as_view()),
    path("student/payout-methods", StudentPayoutMethodListCreateView.as_view()),
    path("student/payout-methods/<int:pm_id>", StudentPayoutMethodDetailView.as_view()),
    path("student/payout-methods/<int:pm_id>/verify", StudentPayoutMethodVerifyView.as_view()),
    path("admin/jobs/<int:job_id>/moderate", AdminModerateJobView.as_view()),
    path("admin/payout-methods/<int:pm_id>/verify", AdminVerifyPayoutMethodView.as_view()),
    path("webhooks/razorpayx", RazorpayXWebhookView.as_view()),
]
