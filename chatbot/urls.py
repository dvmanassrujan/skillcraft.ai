from django.urls import path
from . import views

app_name = 'chatbot'

urlpatterns = [
    path('', views.chat_page_view, name='chat'),
    path('api/message/', views.api_chat_message, name='api_message'),
    path('tools/', views.ai_coach_tools_view, name='tools'),
    path('api/review-code/', views.api_review_code, name='api_review_code'),
    path('api/coach-communication/', views.api_coach_communication, name='api_coach_communication'),
]
