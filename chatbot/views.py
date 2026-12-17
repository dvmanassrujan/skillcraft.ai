import json
import uuid
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse, HttpResponseBadRequest
from courses.models import Course
from enrollments.models import Enrollment
from .models import ChatConversation, ChatMessage
from .services import ChatbotService


def chat_page_view(request):
    """
    Renders the AI student chatbot & course-specific tutor UI (#9).
    """
    session_id = request.session.get('chatbot_session_id')
    if not session_id:
        session_id = str(uuid.uuid4())
        request.session['chatbot_session_id'] = session_id

    conversation, _ = ChatConversation.objects.get_or_create(
        session_id=session_id,
        defaults={'user': request.user if request.user.is_authenticated else None}
    )

    if request.user.is_authenticated and not conversation.user:
        conversation.user = request.user
        conversation.save()

    messages = conversation.messages.all().order_by('timestamp')
    learning_profile = ChatbotService.get_student_learning_profile(request.user) if request.user.is_authenticated else None
    if request.user.is_authenticated:
        if request.user.is_trainer or request.user.is_administrator:
            tutor_courses = Course.objects.filter(is_published=True).order_by('title')
        else:
            enrolled_ids = Enrollment.objects.filter(user=request.user, is_active=True).values_list('course_id', flat=True)
            tutor_courses = Course.objects.filter(id__in=enrolled_ids, is_published=True).order_by('title')
    else:
        tutor_courses = Course.objects.none()

    selected_course_id = request.GET.get('course_id', '').strip()
    return render(request, 'chatbot/chat.html', {
        'conversation': conversation,
        'messages': messages,
        'learning_profile': learning_profile,
        'tutor_courses': tutor_courses,
        'selected_course_id': selected_course_id,
    })


def api_chat_message(request):
    """
    Handles user chat prompt, executes RAG retrieval (optionally scoped to a course) and returns AI mentor response.
    """
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")

    try:
        data = json.loads(request.body)
        query = data.get('message', '').strip()
        raw_course_id = data.get('course_id')
        course_id = int(raw_course_id) if str(raw_course_id or '').isdigit() else None

        if not query:
            return JsonResponse({'status': 'error', 'message': 'Message cannot be empty.'}, status=400)

        session_id = request.session.get('chatbot_session_id')
        if not session_id:
            session_id = str(uuid.uuid4())
            request.session['chatbot_session_id'] = session_id

        conversation, _ = ChatConversation.objects.get_or_create(
            session_id=session_id,
            defaults={'user': request.user if request.user.is_authenticated else None}
        )

        if request.user.is_authenticated and not conversation.user:
            conversation.user = request.user
            conversation.save()

        # Save user message
        ChatMessage.objects.create(
            conversation=conversation,
            sender=ChatMessage.Sender.USER,
            content=query
        )

        # Generate grounded response
        user = request.user if request.user.is_authenticated else None
        response_text, sources = ChatbotService.answer_query(user=user, query=query, course_id=course_id)

        # Save assistant message
        bot_msg = ChatMessage.objects.create(
            conversation=conversation,
            sender=ChatMessage.Sender.ASSISTANT,
            content=response_text,
            sources_used=sources
        )

        return JsonResponse({
            'status': 'success',
            'response': response_text,
            'sources': sources,
            'timestamp': bot_msg.timestamp.strftime('%I:%M %p')
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


@login_required
def ai_coach_tools_view(request):
    """Interactive AI Code Reviewer (#7) and Communication & Presentation Coach (#8) workspace."""
    return render(request, 'chatbot/ai_tools.html')


@login_required
def api_review_code(request):
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")
    try:
        data = json.loads(request.body or '{}')
    except Exception:
        data = {}
    code = data.get('code', '')
    language = data.get('language', 'python')
    context_note = data.get('context_note', '')
    review = ChatbotService.review_code(code=code, language=language, context_note=context_note)
    return JsonResponse({'status': 'success', 'review': review})


@login_required
def api_coach_communication(request):
    if request.method != 'POST':
        return HttpResponseBadRequest("POST required")
    try:
        data = json.loads(request.body or '{}')
    except Exception:
        data = {}
    speech_text = data.get('speech_text', '')
    prompt_topic = data.get('prompt_topic', '')
    coaching = ChatbotService.coach_communication(speech_text=speech_text, prompt_topic=prompt_topic)
    return JsonResponse({'status': 'success', 'coaching': coaching})
