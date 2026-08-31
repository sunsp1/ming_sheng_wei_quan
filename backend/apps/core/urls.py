"""apps/core 路由。"""
from django.urls import path

from apps.core import views

app_name = 'core'

urlpatterns = [
    path('auth/register/', views.RegisterView.as_view(), name='register'),
    path('auth/login/', views.LoginView.as_view(), name='login'),
    path('auth/refresh/', views.RefreshView.as_view(), name='refresh'),
    path('auth/logout/', views.LogoutView.as_view(), name='logout'),
    path('auth/me/', views.MeView.as_view(), name='me'),

    # 维权记录（AI Agent 异步分析）
    path('dispute/submit/', views.DisputeSubmitView.as_view(), name='dispute-submit'),
    path('dispute/history/', views.DisputeHistoryView.as_view(), name='dispute-history'),
    path('dispute/detail/<int:pk>/', views.DisputeDetailView.as_view(), name='dispute-detail'),
    path('dispute/detail/<int:pk>/tools/', views.DisputeToolRunView.as_view(), name='dispute-tool-run'),
]
