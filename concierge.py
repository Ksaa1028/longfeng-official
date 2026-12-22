"""Bailian application gateway. No chat records are written to Feishu."""
import hashlib
import hmac
import json
import os
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen

APP = os.getenv('BAILIAN_APP_ID', '').strip()
KEY = os.getenv('DASHSCOPE_API_KEY', '').strip()


def sign(sid):
    return hmac.new(KEY.encode(), (APP + ':' + sid).encode(), hashlib.sha256).hexdigest()


def events(response):
    with response:
        sid = ''
        answered = False
        try:
            for line in response:
                if not line.startswith(b'data:'):
                    continue
                raw = line[5:].strip()
                if not raw or raw == b'[DONE]':
                    break
                output = json.loads(raw)['output']
                sid = output.get('session_id') or sid
                delta = output.get('text')
                if delta:
                    answered = answered or bool(delta.strip())
                    yield (json.dumps({'delta': delta}) + '\n').encode()
                if output.get('finish_reason') == 'stop' and answered and sid:
                    yield (json.dumps({'session': sid + '.' + sign(sid)}) + '\n').encode()
                    return
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        yield b'{"error":"incomplete"}\n'


def chat(data, reply, stream):
    message = data.get('message')
    session = data.get('session', '')
    if not isinstance(message, str) or not 0 < len(message.strip()) <= 500:
        return reply(400)
    if not isinstance(session, str) or len(session) > 256:
        return reply(400)
    if not KEY or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', APP):
        return reply(503)
    content = {'prompt': (
        '官网客服提示：你是其其利亚，草原女孩。小羊是云朵朵，小牛是毕力格。'
        '商场业务问题请先检索关联知识库，逐项回答，不猜测。商场常规营业时间09:00–21:00，'
        '1F服务台0470-8315555，3F其其利亚儿童乐园0470-8550888，招商15714707658。'
        '只回答顾客问到的内容，用简短纯文本，不使用Markdown。'
        '如需页面引导，可在末尾附对应标记，如【品牌目录】【其其利亚】【地图导航】'
        '【服务台】【招商合作】【招商热线】【品牌许愿】【实时资讯】【乐园电话】。\n'
        '顾客提问：' + message.strip()
    )}
    if session:
        sid, _, signature = session.partition('.')
        if not sid or not signature.isascii() or not hmac.compare_digest(signature, sign(sid)):
            return reply(400)
        content['session_id'] = sid
    req = Request(f'https://dashscope.aliyuncs.com/api/v1/apps/{APP}/completion',
                  json.dumps({'input': content, 'parameters': {'incremental_output': True}, 'debug': {}}).encode(),
                  {'X-DashScope-SSE': 'enable', 'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    try:
        response = urlopen(req, timeout=30)
    except HTTPError as error:
        error.close()
        return reply(429 if error.code == 429 else 502)
    except OSError:
        return reply(502)
    return stream(events(response))
