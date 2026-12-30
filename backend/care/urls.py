from django.urls import path
from .views import (
    AdminResolveDisputeView,
    CoordinatorListView,
    DocumentDeleteView,
    DocumentDownloadView,
    DocumentListCreateView,
    RatingListView,
    SeniorDetailView,
    SeniorSosView,
    TransactionListView,
    VisitActionView,
    VisitListCreateView,
    VisitRateView,
    VitalsView,
)

urlpatterns = [
    path("coordinators", CoordinatorListView.as_view()),
    path("seniors/<int:senior_id>", SeniorDetailView.as_view()),
    path("senior/sos", SeniorSosView.as_view()),
    path("visits", VisitListCreateView.as_view()),
    path("visits/<int:visit_id>/action", VisitActionView.as_view()),
    path("visits/<int:visit_id>/rate", VisitRateView.as_view()),
    path("vitals", VitalsView.as_view()),
    path("documents", DocumentListCreateView.as_view()),
    path("documents/<int:doc_id>/download", DocumentDownloadView.as_view()),
    path("documents/<int:doc_id>", DocumentDeleteView.as_view()),
    path("transactions", TransactionListView.as_view()),
    path("ratings", RatingListView.as_view()),
    path("admin/visits/<int:visit_id>/resolve-dispute", AdminResolveDisputeView.as_view()),
]
