"""Local preview with the signed-in Feishu CLI. Run from the site directory."""
import json
import re
import subprocess
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

config = json.loads((Path.home() / '.longfeng-preview.json').read_text(encoding='utf-8-sig'))
BASE, WISH, LEASE = config['BASE'], config['WISH'], config['LEASE']
CATEGORIES = dict(fashion='服饰与零售', food='餐饮与饮品', family='亲子与娱乐',
                  service='生活服务', other='其他')
DIRECTIONS = dict(brand='品牌入驻', space='场地合作', other='其他合作')
HOST = '127.0.0.1:8088'
write_lock = threading.Lock()
last_write = {}


def base(action, table, *args, cwd=None):
    result = subprocess.run(['lark-cli', 'base', action, '--as', 'user',
                             '--base-token', BASE, '--table-id', table,
                             '--format', 'json', *args], cwd=cwd,
                            capture_output=True, timeout=10)
    if result.returncode:
        raise OSError('Feishu request failed')
    return json.loads(result.stdout)['data']


def save(table, fields, *args):
    # Keep contact details out of process arguments and the public directory.
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, 'entry.json').write_text(json.dumps(fields), encoding='utf8')
        base('+record-upsert', table, '--json', '@entry.json', *args, cwd=folder)


def public_wishes():
    rows = base('+record-list', WISH, '--limit', '6',
                '--filter-json', '{"conjunction":"and","conditions":[{"field":"官网显示","operator":"is","value":["展示"]}]}',
                '--sort-json', '[{"field":"提交时间","desc":true}]')
    wishes = []
    for rid, values in zip(rows['record_id_list'], rows['data']):
        row = dict(zip(rows['fields'], values))
        if row.get('官网显示') != ['展示'] or not row.get('品牌或店铺'):
            continue
        category = next((k for k, v in CATEGORIES.items() if v == row['业态']), '')
        wishes.append(dict(id=rid, status='approved', category=category,
                           brand=row['品牌或店铺'], reason=row['期待原因'] or '',
                           likes=int(row['点赞数'] or 0)))
    return wishes


def submission(data, leasing):
    def field(key, limit, required=True):
        value = data.get(key, '')
        if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
            raise ValueError
        return value.strip()

    brand = field('brand', 80)
    category = field('category', 12, False)
    choices = DIRECTIONS if leasing else CATEGORIES
    if category and category not in choices:
        raise ValueError
    if leasing:
        phone = field('phone', 30)
        if not re.fullmatch(r'[+0-9() -]{5,30}', phone) or not re.search('[0-9]', phone):
            raise ValueError
        return LEASE, {'品牌或公司': brand, '联系人': field('name', 40), '联系电话': phone,
                       '合作方向': choices.get(category, ''), '合作需求': field('details', 1000)}
    return WISH, {'品牌或店铺': brand, '官网显示': ['隐藏'], '业态': choices.get(category, ''),
                  '期待原因': field('reason', 500, False), '点赞数': 0}


class Site(SimpleHTTPRequestHandler):
    def reply(self, status, cookie=None, **data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        if cookie:
            self.send_header('Set-Cookie', cookie + '; Path=/api/; Max-Age=31536000; HttpOnly; SameSite=Strict')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_head(self):
        path = urlsplit(self.path).path
        if self.headers.get('Host') != HOST:
            return self.reply(403)
        if path == '/api/feedback-status':
            available = {}
            for key, table in [('wishes', WISH), ('leasing', LEASE)]:
                try:
                    base('+record-list', table, '--limit', '1', '--field-id', '提交时间')
                    available[key] = True
                except (OSError, subprocess.TimeoutExpired, ValueError, KeyError):
                    available[key] = False
            return self.reply(200, **available)
        if path == '/api/brand-wishes':
            try:
                wishes = public_wishes()
            except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
                return self.reply(503)
            for wish in wishes:
                wish['liked'] = 'liked_' + wish['id'] + '=1' in self.headers.get('Cookie', '').split('; ')
            return self.reply(200, wishes=wishes)
        target = Path(self.translate_path(path)).resolve()
        if path != '/' and not (target.is_file() and
                (target.is_relative_to(Path.cwd() / 'assets') or
                 target.parent == Path.cwd() and target.suffix in ('.html', '.css', '.js'))):
            return self.reply(404)
        return super().send_head()

    def do_POST(self):
        path = urlsplit(self.path).path
        like = re.fullmatch(r'/api/brand-wishes/(rec[a-zA-Z0-9]+)/like', path)
        if self.headers.get('Host') != HOST or self.headers.get('Origin', 'http://' + HOST) != 'http://' + HOST:
            return self.reply(403)
        if not like and path not in ('/api/brand-wishes', '/api/leasing-inquiries'):
            return self.reply(404)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 16384 or self.headers.get_content_type() != 'application/json':
                return self.reply(400)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                return self.reply(400)
            if not like:
                table, fields = submission(data, path.endswith('leasing-inquiries'))
        except (ValueError, RecursionError):
            return self.reply(400)
        with write_lock:
            try:
                if like:
                    rid = like[1]
                    wish = next((w for w in public_wishes() if w['id'] == rid), None)
                    if not wish:
                        return self.reply(404)
                    cookie = 'liked_' + rid + '=1'
                    if cookie in self.headers.get('Cookie', '').split('; '):
                        return self.reply(409)
                    count = wish['likes'] + 1
                    save(WISH, {'点赞数': count}, '--record-id', rid)
                    return self.reply(200, cookie=cookie, likes=count)
                if time.monotonic() - last_write.get(table, -10) < 5:
                    return self.reply(429)
                save(table, fields)
                last_write[table] = time.monotonic()
                self.reply(201, ok=True)
            except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
                self.reply(503)


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', 8088), Site).serve_forever()
