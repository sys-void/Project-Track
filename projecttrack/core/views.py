import uuid
import zipfile

from django.db import transaction
from django.utils.text import get_valid_filename



from pathlib import Path
import mimetypes
from django.http import FileResponse
from django.conf import settings
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .auth import (
    current_user,
    hash_password,
    login_required,
    role_required,
    verify_password,
)
from .db import execute, fetch_all, fetch_one


def home(request):
    if request.session.get('user_id'):
        user = current_user(request)
        if user:
            if user['role'] == 'TEACHER':
                return redirect('teacher_dashboard')
            return redirect('student_dashboard')

    return render(request, 'core/home.html')


def login_view(request):
    if request.session.get('user_id'):
        user = current_user(request)
        if user:
            if user['role'] == 'TEACHER':
                return redirect('teacher_dashboard')
            return redirect('student_dashboard')

    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')

        user = fetch_one(
            'SELECT user_id, full_name, email, password_hash, role '
            'FROM users WHERE email = %s AND is_active = 1',
            [email]
        )

        if user and verify_password(user['password_hash'], password):
            request.session.flush()
            request.session['user_id'] = user['user_id']
            request.session['role'] = user['role']

            if user['role'] == 'TEACHER':
                return redirect('teacher_dashboard')
            return redirect('student_dashboard')

        messages.error(request, 'Invalid email or password.')

    return render(request, 'auth/login.html')


def register_view(request):
    if request.method == 'POST':
        name = request.POST.get('full_name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        role = request.POST.get('role', 'STUDENT')

        if role not in ('STUDENT', 'TEACHER'):
            role = 'STUDENT'

        if len(name) < 2 or len(email) < 5 or len(password) < 8:
            messages.error(
                request,
                'Enter a valid name, email, and password of at least 8 characters.'
            )
            return render(request, 'auth/register.html')

        if fetch_one('SELECT user_id FROM users WHERE email = %s', [email]):
            messages.error(request, 'An account with that email already exists.')
            return render(request, 'auth/register.html')

        execute(
            'INSERT INTO users (full_name, email, password_hash, role) '
            'VALUES (%s, %s, %s, %s)',
            [name, email, hash_password(password), role]
        )

        messages.success(request, 'Account created. You can now sign in.')
        return redirect('login')

    return render(request, 'auth/register.html')


def logout_view(request):
    request.session.flush()
    return redirect('home')


@role_required('STUDENT')
def student_dashboard(request):
    user = current_user(request)

    projects = fetch_all(
        '''SELECT p.*, t.full_name AS supervisor_name
           FROM projects p
           LEFT JOIN users t ON t.user_id = p.supervisor_id
           WHERE p.student_id = %s
           ORDER BY p.updated_at DESC''',
        [user['user_id']]
    )

    return render(request, 'student/dashboard.html', {
        'user': user,
        'projects': projects,
    })


@role_required('TEACHER')
def teacher_dashboard(request):
    user = current_user(request)

    projects = fetch_all(
        '''SELECT p.*, s.full_name AS student_name
           FROM projects p
           JOIN users s ON s.user_id = p.student_id
           ORDER BY p.updated_at DESC'''
    )

    return render(request, 'teacher/dashboard.html', {
        'user': user,
        'projects': projects,
    })


@role_required('STUDENT')
def project_create(request):
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        problem = request.POST.get('problem_statement', '').strip()
        tech = request.POST.get('tech_stack', '').strip()
        workflow = request.POST.get('user_workflow', '').strip()
        objectives = request.POST.get('objectives', '').strip()

        if not all([title, problem, tech, workflow]):
            messages.error(
                request,
                'Title, problem statement, tech stack and user workflow are required.'
            )
            return render(request, 'student/project_form.html')

        user = current_user(request)

        _, project_id = execute(
            '''INSERT INTO projects
               (title, problem_statement, objectives, tech_stack,
                user_workflow, student_id, status)
               VALUES (%s, %s, %s, %s, %s, %s, 'DRAFT')''',
            [title, problem, objectives, tech, workflow, user['user_id']]
        )

        messages.success(
            request,
            'Project created. Review the details before submitting the title.'
        )
        return redirect('student_project_detail', project_id=project_id)

    return render(request, 'student/project_form.html')


def get_project(project_id, user):
    project = fetch_one(
        '''SELECT p.*, s.full_name AS student_name,
                  s.email AS student_email,
                  t.full_name AS supervisor_name
           FROM projects p
           JOIN users s ON s.user_id = p.student_id
           LEFT JOIN users t ON t.user_id = p.supervisor_id
           WHERE p.project_id = %s''',
        [project_id]
    )

    if not project:
        raise Http404

    if (
        user['role'] == 'STUDENT'
        and project['student_id'] != user['user_id']
    ):
        raise Http404

    return project


def _render_project_detail(request, project_id, user):
    project = get_project(project_id, user)

    feedback = fetch_all(
        '''SELECT f.*, u.full_name AS teacher_name
           FROM feedback f
           JOIN users u ON u.user_id = f.teacher_id
           WHERE f.project_id = %s
           ORDER BY f.created_at DESC''',
        [project_id]
    )

    progress = fetch_all(
        '''SELECT pr.*, u.full_name AS student_name
           FROM progress_updates pr
           JOIN users u ON u.user_id = pr.student_id
           WHERE pr.project_id = %s
           ORDER BY pr.submitted_at DESC''',
        [project_id]
    )

    submissions = fetch_all(
        '''SELECT ps.*, u.full_name AS submitter
           FROM project_submissions ps
           JOIN users u ON u.user_id = ps.submitted_by
           WHERE ps.project_id = %s
           ORDER BY ps.submitted_at DESC''',
        [project_id]
    )

    evaluations = fetch_all(
        '''SELECT e.*, u.full_name AS evaluator
           FROM evaluations e
           JOIN users u ON u.user_id = e.evaluator_id
           WHERE e.project_id = %s
           ORDER BY e.evaluated_at DESC''',
        [project_id]
    )

    viva = fetch_one(
        '''SELECT * FROM viva_schedules
           WHERE project_id = %s
           ORDER BY scheduled_date DESC, start_time DESC
           LIMIT 1''',
        [project_id]
    )

    return render(request, 'core/project_detail.html', {
        'user': user,
        'project': project,
        'feedback': feedback,
        'progress': progress,
        'submissions': submissions,
        'evaluations': evaluations,
        'viva': viva,
    })


@role_required('STUDENT')
def student_project_detail(request, project_id):
    user = current_user(request)
    return _render_project_detail(request, project_id, user)


@role_required('TEACHER')
def teacher_project_detail(request, project_id):
    user = current_user(request)
    return _render_project_detail(request, project_id, user)


@login_required
def project_detail(request, project_id):
    user = current_user(request)

    if not user:
        return redirect('login')

    if user['role'] == 'TEACHER':
        return redirect('teacher_project_detail', project_id=project_id)

    return redirect('student_project_detail', project_id=project_id)


def project_detail_url_name(user):
    if user['role'] == 'TEACHER':
        return 'teacher_project_detail'
    return 'student_project_detail'


@role_required('STUDENT')
@require_POST
def submit_title(request, project_id):
    user = current_user(request)
    project = get_project(project_id, user)

    if project['status'] not in ('DRAFT', 'REVISION_REQUIRED'):
        messages.error(
            request,
            'This project is not waiting for a title submission.'
        )
        return redirect(project_detail_url_name(user), project_id=project_id)

    execute(
        'UPDATE projects SET status = %s WHERE project_id = %s',
        ['TITLE_SUBMITTED', project_id]
    )

    messages.success(request, 'Title submitted for teacher review.')
    return redirect(project_detail_url_name(user), project_id=project_id)


@role_required('STUDENT')
@require_POST
def add_progress(request, project_id):
    user = current_user(request)
    project = get_project(project_id, user)

    if project['status'] not in (
        'TITLE_SUBMITTED',
        'TITLE_APPROVED',
        'PROPOSAL_SUBMITTED',
        'IN_PROGRESS',
        'MIDTERM_EVALUATION',
    ):
        messages.error(request, 'Progress updates are not available at this stage.')
        return redirect(project_detail_url_name(user), project_id=project_id)

    percentage = request.POST.get('progress_percentage', '0')
    description = request.POST.get('description', '').strip()
    blockers = request.POST.get('blockers', '').strip()

    try:
        pct = float(percentage)
        if not 0 <= pct <= 100:
            raise ValueError
    except ValueError:
        messages.error(request, 'Progress percentage must be between 0 and 100.')
        return redirect(project_detail_url_name(user), project_id=project_id)

    execute(
        '''INSERT INTO progress_updates
           (project_id, student_id, progress_percentage, description, blockers)
           VALUES (%s, %s, %s, %s, %s)''',
        [project_id, user['user_id'], pct, description, blockers]
    )

    if project['status'] == 'TITLE_APPROVED':
        execute(
            'UPDATE projects SET status = %s WHERE project_id = %s',
            ['IN_PROGRESS', project_id]
        )

    messages.success(request, 'Progress update added.')
    return redirect(project_detail_url_name(user), project_id=project_id)



MAX_SUBMISSION_SIZE = 10 * 1024 * 1024  # 10 MB

ALLOWED_SUBMISSION_EXTENSIONS = {
    '.pdf',
    '.doc',
    '.docx',
    '.ppt',
    '.pptx',
    '.txt',
    '.jpg',
    '.jpeg',
    '.png',
    '.gif',
    '.webp',
}


def is_valid_submission_file(uploaded, extension):
    """Check that the uploaded file content matches its extension."""

    try:
        uploaded.seek(0)
        header = uploaded.read(16)
        uploaded.seek(0)

        if extension == '.pdf':
            return header.startswith(b'%PDF-')

        if extension in {'.jpg', '.jpeg'}:
            return header.startswith(b'\xff\xd8\xff')

        if extension == '.png':
            return header.startswith(b'\x89PNG\r\n\x1a\n')

        if extension == '.gif':
            return header.startswith((b'GIF87a', b'GIF89a'))

        if extension == '.webp':
            return (
                len(header) >= 12
                and header[:4] == b'RIFF'
                and header[8:12] == b'WEBP'
            )

        if extension in {'.doc', '.ppt'}:
            # Legacy Microsoft Office OLE file signature.
            return header.startswith(
                b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
            )

        if extension in {'.docx', '.pptx'}:
            with zipfile.ZipFile(uploaded) as archive:
                names = set(archive.namelist())

            if '[Content_Types].xml' not in names:
                return False

            if extension == '.docx':
                return 'word/document.xml' in names

            return 'ppt/presentation.xml' in names

        if extension == '.txt':
            # Only accept valid UTF-8 text.
            uploaded.seek(0)
            uploaded.read().decode('utf-8-sig')
            return True

        return False

    except (
        UnicodeDecodeError,
        zipfile.BadZipFile,
        OSError,
        ValueError,
    ):
        return False

    finally:
        uploaded.seek(0)




@role_required('STUDENT')
@require_POST
def add_submission(request, project_id):
    user = current_user(request)
    project = get_project(project_id, user)

    uploaded = request.FILES.get('document')
    submission_type = request.POST.get(
        'submission_type', 'FORMAL_PROPOSAL'
    )

    allowed_types = {
        'INFORMAL_PROPOSAL',
        'FORMAL_PROPOSAL',
        'MIDTERM_DOCUMENT',
        'FINAL_DOCUMENT',
        'VIVA_PRESENTATION',
    }

    if not uploaded or submission_type not in allowed_types:
        messages.error(
            request,
            'Choose a valid document and submission type.'
        )
        return redirect(
            project_detail_url_name(user),
            project_id=project_id
        )

    # Check file size.
    if uploaded.size > MAX_SUBMISSION_SIZE:
        messages.error(
            request,
            'File is too large. Maximum allowed size is 10 MB.'
        )
        return redirect(
            project_detail_url_name(user),
            project_id=project_id
        )

    # Extract and validate the original filename.
    original_name = uploaded.name.replace('\\', '/').rsplit('/', 1)[-1]
    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_SUBMISSION_EXTENSIONS:
        messages.error(
            request,
            'Unsupported file type. Please upload an allowed document or image.'
        )
        return redirect(
            project_detail_url_name(user),
            project_id=project_id
        )

    # Check actual file content, not only the extension.
    if not is_valid_submission_file(uploaded, extension):
        messages.error(
            request,
            'The file content does not match its file type or the file is invalid.'
        )
        return redirect(
            project_detail_url_name(user),
            project_id=project_id
        )

    # Sanitize the original filename for display and downloads.
    original_stem = get_valid_filename(
        Path(original_name).stem
    ).strip('._')

    if not original_stem:
        original_stem = 'document'

    safe_name = f'{original_stem[:180]}{extension}'

    media_root = Path(settings.MEDIA_ROOT).resolve()
    folder = media_root / 'submissions' / str(project_id)
    folder.mkdir(parents=True, exist_ok=True)

    # Verify that the destination remains inside MEDIA_ROOT.
    folder = folder.resolve()

    if not folder.is_relative_to(media_root):
        raise Http404

    # Generate a unique physical filename.
    stored_name = f'{uuid.uuid4().hex}{extension}'
    target = folder / stored_name

    relative_path = (
        target.relative_to(media_root).as_posix()
    )

    saved_file = None

    try:
        with transaction.atomic():

            # Lock this project while calculating the next version.
            fetch_one(
                '''SELECT project_id
                   FROM projects
                   WHERE project_id = %s
                   FOR UPDATE''',
                [project_id]
            )

            previous = fetch_one(
                '''SELECT COALESCE(MAX(version_number), 0) AS v
                   FROM project_submissions
                   WHERE project_id = %s
                   AND submission_type = %s''',
                [project_id, submission_type]
            )

            version = int(previous['v']) + 1

            # Exclusive creation prevents accidental overwriting.
            saved_file = target

            with target.open('xb') as destination:
                for chunk in uploaded.chunks():
                    destination.write(chunk)

            execute(
                '''INSERT INTO project_submissions
                   (project_id, submission_type, file_name,
                    file_path, version_number, submitted_by)
                   VALUES (%s, %s, %s, %s, %s, %s)''',
                [
                    project_id,
                    submission_type,
                    safe_name,
                    relative_path,
                    version,
                    user['user_id'],
                ]
            )

            if submission_type == 'FORMAL_PROPOSAL':
                execute(
                    '''UPDATE projects
                       SET status = %s
                       WHERE project_id = %s''',
                    ['PROPOSAL_SUBMITTED', project_id]
                )

            elif submission_type == 'FINAL_DOCUMENT':
                execute(
                    '''UPDATE projects
                       SET status = %s
                       WHERE project_id = %s''',
                    ['FINAL_SUBMISSION', project_id]
                )

    except Exception:
        # Remove the newly written file if the database operation fails.
        if saved_file and saved_file.exists():
            saved_file.unlink()

        raise

    messages.success(
        request,
        'Document submitted successfully.'
    )

    return redirect(
        project_detail_url_name(user),
        project_id=project_id
    )

@login_required
def download_submission(request, project_id, submission_id):
    user = current_user(request)

    if not user:
        return redirect('login')

    # Verify that this user can access the project.
    get_project(project_id, user)

    submission = fetch_one(
        '''SELECT submission_id, file_name, file_path
           FROM project_submissions
           WHERE submission_id = %s AND project_id = %s''',
        [submission_id, project_id]
    )

    if not submission:
        raise Http404

    media_root = Path(settings.MEDIA_ROOT).resolve()
    file_path = (media_root / submission['file_path']).resolve()

    # Prevent access to files outside the media directory.
    if not file_path.is_relative_to(media_root):
        raise Http404

    if not file_path.is_file():
        raise Http404

    return FileResponse(
        file_path.open('rb'),
        as_attachment=True,
        filename=submission['file_name']
    )


@login_required
def preview_submission(request, project_id, submission_id):
    user = current_user(request)

    if not user:
        return redirect('login')

    # Verify project access.
    get_project(project_id, user)

    submission = fetch_one(
        '''SELECT submission_id, file_name, file_path
           FROM project_submissions
           WHERE submission_id = %s AND project_id = %s''',
        [submission_id, project_id]
    )

    if not submission:
        raise Http404

    # Allow only PDF and common image formats.
    content_type, _ = mimetypes.guess_type(submission['file_name'])

    allowed_types = {
        'application/pdf',
        'image/jpeg',
        'image/png',
        'image/gif',
        'image/webp',
    }

    if content_type not in allowed_types:
        raise Http404

    media_root = Path(settings.MEDIA_ROOT).resolve()
    file_path = (media_root / submission['file_path']).resolve()

    # Prevent access outside the media directory.
    if not file_path.is_relative_to(media_root):
        raise Http404

    if not file_path.is_file():
        raise Http404

    response = FileResponse(
        file_path.open('rb'),
        content_type=content_type,
        as_attachment=False,
        filename=submission['file_name']
    )

    response['X-Content-Type-Options'] = 'nosniff'

    return response




@role_required('TEACHER')
@require_POST
def review_project(request, project_id):
    user = current_user(request)
    project = get_project(project_id, user)

    decision = request.POST.get('decision')
    text = request.POST.get('feedback', '').strip()

    allowed = {'APPROVED', 'REJECTED', 'REVISION_REQUIRED'}

    if decision not in allowed or not text:
        messages.error(request, 'Choose a decision and provide feedback.')
        return redirect(project_detail_url_name(user), project_id=project_id)

    if decision == 'APPROVED':
        next_status = (
            'TITLE_APPROVED'
            if project['status'] == 'TITLE_SUBMITTED'
            else 'IN_PROGRESS'
        )
    else:
        next_status = 'REVISION_REQUIRED'

    execute(
        '''INSERT INTO feedback
           (project_id, teacher_id, feedback_text, decision)
           VALUES (%s, %s, %s, %s)''',
        [project_id, user['user_id'], text, decision]
    )

    execute(
        'UPDATE projects SET supervisor_id = %s, status = %s WHERE project_id = %s',
        [user['user_id'], next_status, project_id]
    )

    messages.success(request, 'Review recorded.')
    return redirect(project_detail_url_name(user), project_id=project_id)


@role_required('TEACHER')
@require_POST
def schedule_viva(request, project_id):
    user = current_user(request)
    get_project(project_id, user)

    date = request.POST.get('scheduled_date')
    start = request.POST.get('start_time')
    end = request.POST.get('end_time')
    venue = request.POST.get('venue', '').strip()

    if not date or not start or not end:
        messages.error(request, 'Date and times are required.')
        return redirect(project_detail_url_name(user), project_id=project_id)

    execute(
        '''INSERT INTO viva_schedules
           (project_id, scheduled_date, start_time, end_time, venue, created_by)
           VALUES (%s, %s, %s, %s, %s, %s)''',
        [project_id, date, start, end, venue, user['user_id']]
    )

    execute(
        'UPDATE projects SET status = %s WHERE project_id = %s',
        ['VIVA_SCHEDULED', project_id]
    )

    messages.success(request, 'Viva scheduled.')
    return redirect(project_detail_url_name(user), project_id=project_id)


@role_required('TEACHER')
@require_POST
def add_evaluation(request, project_id):
    user = current_user(request)
    get_project(project_id, user)

    evaluation_type = request.POST.get('evaluation_type', 'FINAL_REVIEW')
    marks = request.POST.get('marks', '').strip() or None
    comments = request.POST.get('comments', '').strip()

    if evaluation_type not in {
        'MIDTERM',
        'VIVA',
        'FINAL_REVIEW',
        'POST_PROJECT',
    }:
        messages.error(request, 'Invalid evaluation type.')
        return redirect(project_detail_url_name(user), project_id=project_id)

    execute(
        '''INSERT INTO evaluations
           (project_id, evaluator_id, evaluation_type, marks, comments)
           VALUES (%s, %s, %s, %s, %s)''',
        [
            project_id,
            user['user_id'],
            evaluation_type,
            marks,
            comments,
        ]
    )

    if evaluation_type == 'POST_PROJECT':
        execute(
            'UPDATE projects SET status = %s WHERE project_id = %s',
            ['COMPLETED', project_id]
        )

    messages.success(request, 'Evaluation recorded.')
    return redirect(project_detail_url_name(user), project_id=project_id)

