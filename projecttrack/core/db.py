from django.db import connection


def fetch_one(sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [c[0] for c in cursor.description] if cursor.description else []
        row = cursor.fetchone()
    return dict(zip(columns, row)) if row else None


def fetch_all(sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [c[0] for c in cursor.description] if cursor.description else []
        rows = cursor.fetchall()
    return [dict(zip(columns, row)) for row in rows]


def execute(sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.rowcount, cursor.lastrowid
