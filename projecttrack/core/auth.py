
from functools import wraps

from django.shortcuts import redirect
from django.contrib import messages

from argon2 import PasswordHasher
from argon2.exceptions import (
    VerifyMismatchError,
    VerificationError,
    InvalidHashError,
)

from .db import fetch_one

ph = PasswordHasher()


def hash_password(password: str) -> str:
    return ph.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return ph.verify(stored_hash, password)
    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError,
        TypeError,
    ):
        return False


def current_user(request):
    user_id = request.session.get('user_id')

    if not user_id:
        return None

    return fetch_one(
        '''
        SELECT user_id, full_name, email, role
        FROM users
        WHERE user_id = %s AND is_active = 1
        ''',
        [user_id]
    )


def login_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        user = current_user(request)

        if not user:
            request.session.flush()
            messages.info(request, 'Please sign in to continue.')
            return redirect('login')

        return view(request, *args, **kwargs)

    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = current_user(request)

            if not user:
                request.session.flush()
                messages.info(request, 'Please sign in to continue.')
                return redirect('login')

            if user['role'] != role:
                messages.error(
                    request,
                    'You do not have permission to access that page.'
                )

                if user['role'] == 'TEACHER':
                    return redirect('teacher_dashboard')

                return redirect('student_dashboard')

            return view(request, *args, **kwargs)

        return wrapped

    return decorator

