"""Same-origin feedback API. Run with one threaded WSGI worker behind Nginx."""
import json
import logging
import os
import re
import threading
import time
from http import HTTPStatus
from urllib.request import Request, urlopen

from concierge import chat
from feedback_fields import CATEGORIES, submission

APP_ID = os.environ['FEISHU_APP_ID']
SECRET = os.environ['FEISHU_APP_SECRET']
BASE = os.environ['FEISHU_BASE']
WISH = os.environ['FEISHU_WISH']
LEASE = os.environ['FEISHU_LEASE']
ORIGINS = set(os.environ['SITE_ORIGINS'].split())
if not all((APP_ID, SECRET, BASE, WISH, LEASE, ORIGINS)) or WISH == LEASE:
    raise ValueError('Invalid feedback configuration')

token_lock = threading.Lock()
write_lock = threading.Lock()
token, expires = '', 0
wall_lock = threading.Lock()
wall, refresh_at = [], 0


def request(path, body, auth=None, method='POST'):
    headers = {'Content-Type': 'application/json'}
    if auth:
        headers['Authorization'] = 'Bearer ' + auth
    req = Request('https://open.feishu.cn/open-apis/' + path,
                  json.dumps(body).encode(), headers, method=method)
    with urlopen(req, timeout=5) as response:
        result = json.load(response)
    if result.get('code') != 0:
        logging.error('Feishu API error code %s', result.get('code'))
        raise OSError('Feishu request failed')
    return result


def access_token():
    global token, expires
    with token_lock:
        if time.monotonic() >= expires:
            result = request('auth/v3/tenant_access_token/internal',
                             {'app_id': APP_ID, 'app_secret': SECRET})
            token = result['tenant_access_token']
            expires = time.monotonic() + int(result['expire']) - 120
        return token


def records(table, suffix, data, method='POST'):
    path = f'bitable/v1/apps/{BASE}/tables/{table}/records{suffix}'
    return request(path, data, access_token(), method)['data']


def text(value):
    if isinstance(value, list):
        return ''.join(part.get('text', '') for part in value if isinstance(part, dict))
    return value if isinstance(value, str) else ''


def public_wishes(fresh=False):
    global wall, refresh_at
    with wall_lock:
        if not fresh and time.monotonic() < refresh_at:
            return wall
        result = records(WISH, '/search?page_size=6', {
            'field_names': ['品牌或店铺', '官网显示', '业态', '期待原因', '点赞数'],
            'filter': {'conjunction': 'and', 'conditions': [
                {'field_name': '官网显示', 'operator': 'is', 'value': ['展示']}]},
            'sort': [{'field_name': '提交时间', 'desc': True}]})
        wishes = []
        for item in result.get('items') or []:
            row = item['fields']
            brand = text(row.get('品牌或店铺'))
            if row.get('官网显示') != '展示' or not brand:
                continue
            category = text(row.get('业态'))
            wishes.append(dict(id=item['record_id'], status='approved', brand=brand,
                               category=next((k for k, v in CATEGORIES.items() if v == category), ''),
                               reason=text(row.get('期待原因')), likes=int(row.get('点赞数') or 0)))
        wall, refresh_at = wishes, time.monotonic() + 2
        return wall


def ready(table):
    try:
        records(table, '/search?page_size=1', {'field_names': ['提交时间']})
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def application(env, start_response):
    global refresh_at

    def reply(status, cookie=None, **data):
        body = json.dumps(data).encode()
        headers = [('Content-Type', 'application/json'), ('Content-Length', str(len(body))),
                   ('Cache-Control', 'no-store')]
        if cookie:
            headers.append(('Set-Cookie', cookie + '; Path=/api/; Max-Age=31536000; HttpOnly; Secure; SameSite=Strict'))
        start_response(f'{status} {HTTPStatus(status).phrase}', headers)
        return [body]

    def stream(chunks):
        start_response('200 OK', [('Content-Type', 'application/x-ndjson; charset=utf-8'),
                                  ('Cache-Control', 'no-store, no-transform'),
                                  ('X-Accel-Buffering', 'no')])
        return chunks

    path, method = env['PATH_INFO'], env['REQUEST_METHOD']
    cookies = env.get('HTTP_COOKIE', '').split('; ')
    if method == 'GET' and path == '/api/feedback-status':
        return reply(200, wishes=ready(WISH), leasing=ready(LEASE))
    like = re.fullmatch(r'/api/brand-wishes/(rec[a-zA-Z0-9]{1,64})/like', path)
    leasing = path == '/api/leasing-inquiries'
    if not like and not leasing and path not in ('/api/brand-wishes', '/api/chat'):
        return reply(404)
    try:
        if method == 'GET' and path == '/api/brand-wishes':
            return reply(200, wishes=[dict(w, liked='liked_' + w['id'] + '=1' in cookies)
                                      for w in public_wishes()])
        if method != 'POST':
            return reply(405)
        if env.get('HTTP_ORIGIN') not in ORIGINS:
            return reply(403)
        try:
            size = int(env.get('CONTENT_LENGTH') or 0)
            if not 0 < size <= 16384 or env.get('CONTENT_TYPE', '').split(';')[0] != 'application/json':
                return reply(400)
            data = json.loads(env['wsgi.input'].read(size))
            if not isinstance(data, dict):
                return reply(400)
            if path == '/api/chat':
                return chat(data, reply, stream)
            if not like:
                fields = submission(data, leasing)
        except (ValueError, RecursionError):
            return reply(400)
        with write_lock:
            if not like:
                if not leasing:
                    fields['官网显示'] = '隐藏'
                records(LEASE if leasing else WISH, '', {'fields': fields})
                return reply(201, ok=True)
            rid = like[1]
            cookie = 'liked_' + rid + '=1'
            if cookie in cookies:
                return reply(409)
            wish = next((w for w in public_wishes(fresh=True) if w['id'] == rid), None)
            if not wish:
                return reply(404)
            count = wish['likes'] + 1
            records(WISH, '/' + rid, {'fields': {'点赞数': count}}, 'PUT')
            refresh_at = 0
            return reply(200, cookie=cookie, likes=count)
    except (OSError, ValueError, KeyError, TypeError):
        return reply(503)
