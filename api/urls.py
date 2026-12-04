from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import views

router = DefaultRouter()
router.register('organizations', views.OrganizationViewSet, basename='api-organizations')
router.register('teams', views.TeamViewSet, basename='api-teams')
router.register('projects', views.ProjectViewSet, basename='api-projects')
router.register('tasks', views.TaskViewSet, basename='api-tasks')
router.register('notifications', views.NotificationViewSet, basename='api-notifications')

urlpatterns = [
    path('', views.api_root, name='api-root'),
    path('auth/register/', views.RegisterAPIView.as_view(), name='api-register'),
    path('auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/me/', views.MeAPIView.as_view(), name='api-me'),
    path('', include(router.urls)),
]
