"""Local Workspace server: JSON API + static frontend, loopback only, standard library only.

    pae-app [--port 8770] [--open]

Endpoints
    GET  /api/health                 version and schema identifiers
    GET  /api/presets                Port presets with provenance
    GET  /api/scenarios              User Decision Benchmark index
    GET  /api/scenarios/<id>         one scenario Design Document
    POST /api/preview                Design Document -> Port geometry and per-Port guards
    POST /api/design                 Design Document -> pae.result/1
"""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
import mimetypes
from pathlib import PurePosixPath
from urllib.parse import urlparse
import webbrowser

from . import api
from .design_document import SCHEMA
from .presets import load_presets

VERSION = '1.2.0'
MAX_BODY = 2 * 1024 * 1024
MAX_EXPORT_BODY = 16 * 1024 * 1024  # P5 export carries the document and the full result
PACKAGE = resources.files(__package__)


def scenario_index():
    return json.loads(PACKAGE.joinpath('scenarios', 'index.json').read_text(encoding='utf-8'))


def scenario_document(identifier):
    for entry in scenario_index()['scenarios']:
        if entry['id'] == identifier and entry['file']:
            return json.loads(PACKAGE.joinpath('scenarios', entry['file']).read_text(encoding='utf-8'))
    return None


def static_file(path):
    """Resolve a request path inside the packaged `web/` directory, or None."""
    parts = PurePosixPath(path).parts[1:] or ('index.html',)
    if any(part in ('..', '') or part.startswith('.') for part in parts):
        return None
    node = PACKAGE.joinpath('web', *parts)
    if node.is_dir():
        node = node.joinpath('index.html')
    return node if node.is_file() else None


class Handler(BaseHTTPRequestHandler):
    server_version = f'PAE/{VERSION}'

    def log_message(self, fmt, *args):  # keep the console quiet for users
        pass

    def _send(self, status, body, content_type='application/json; charset=utf-8'):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/api/health':
            return self._send(200, {'status': 'ok', 'version': VERSION, 'design_schema': SCHEMA,
                                    'result_schema': api.RESULT_SCHEMA})
        if path == '/api/presets':
            return self._send(200, {'presets': load_presets()})
        if path == '/api/materials':   # P13: material library (the browser evaluates the same models)
            from . import materials
            return self._send(200, {'materials': materials.catalog()})
        if path == '/api/design/status':   # P13: progress of a design job; the result once it is done
            from urllib.parse import parse_qs
            job = JOBS.get((parse_qs(urlparse(self.path).query).get('job') or [''])[0])
            if job is None:
                return self._send(404, {'error': 'unknown job'})
            body = job.snapshot()
            if job.state in ('done', 'error', 'cancelled'):
                body['result'] = job.result   # kept until MAX_JOBS newer jobs: a lost response can be read again
                body['error'] = job.error
            return self._send(200, body)
        if path == '/api/scenarios':
            return self._send(200, scenario_index())
        if path.startswith('/api/scenarios/'):
            document = scenario_document(path.rsplit('/', 1)[-1])
            return self._send(200, document) if document else self._send(404, {'error': 'unknown scenario'})
        if path.startswith('/api/'):
            return self._send(404, {'error': 'unknown endpoint'})
        node = static_file(path)
        if node is None:
            return self._send(404, b'Not found', 'text/plain; charset=utf-8')
        kind = mimetypes.guess_type(node.name)[0] or 'application/octet-stream'
        if kind.startswith('text/') or kind in ('application/javascript', 'application/json'):
            kind += '; charset=utf-8'
        return self._send(200, node.read_bytes(), kind)

    def do_POST(self):
        path = urlparse(self.path).path
        handlers = {'/api/preview': api.preview, '/api/design': api.design, '/api/whatif': api.whatif, '/api/export': None,
                    '/api/design/start': None, '/api/design/cancel': None, '/api/evaluate': api.evaluate}
        if path not in handlers:
            return self._send(404, {'error': 'unknown endpoint'})
        limit = MAX_EXPORT_BODY if path == '/api/export' else MAX_BODY
        length = int(self.headers.get('Content-Length') or 0)
        if length <= 0 or length > limit:
            return self._send(413 if length > limit else 400, {'error': f'JSON body of at most {limit // 2**20} MB required'})
        try:
            document = json.loads(self.rfile.read(length).decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return self._send(400, {'error': f'invalid JSON: {exc}'})
        if path == '/api/export':
            return self._export(document)
        if path == '/api/design/start':
            return self._send(200, start_job(document))
        if path == '/api/design/cancel':
            job = JOBS.get((document or {}).get('job') if isinstance(document, dict) else None)
            if job is not None:
                job.cancelled = True
            return self._send(200, {'job': getattr(job, 'id', None), 'cancelled': job is not None})
        return self._send(200, handlers[path](document))

    def _export(self, request):
        """P5 design outputs: {document, result, candidate_id?, kinds?} → ZIP."""
        from .outputs import export
        if not isinstance(request, dict) or not isinstance(request.get('document'), dict) or not isinstance(request.get('result'), dict):
            return self._send(400, {'error': 'document and result objects are required'})
        kinds = tuple(k for k in (request.get('kinds') or export.KINDS) if k in export.KINDS) or export.KINDS
        try:
            name, data = export.bundle(request['document'], request['result'], request.get('candidate_id'), kinds, VERSION)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            return self._send(422, {'error': f'cannot export this result: {exc}'})
        self.send_response(200)
        self.send_header('Content-Type', 'application/zip')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Content-Disposition', f'attachment; filename="{name}"')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)


JOBS = {}          # P13: design jobs of this server (progress, cancel); finished jobs leave once read
MAX_JOBS = 8


def start_job(document):
    """Run api.design in its own thread with progress reporting and cancellation."""
    import threading
    from . import progress
    job = progress.Job()
    for old in [j for j in JOBS.values() if j.state != 'running'][:max(0, len(JOBS) - MAX_JOBS + 1)]:
        JOBS.pop(old.id, None)
    JOBS[job.id] = job

    def run():
        import time
        progress.bind(job)
        try:
            job.result = api.design(document)
            job.state = 'done'
        except progress.Cancelled:
            job.state = 'cancelled'
        except Exception as exc:   # reported to the browser and the console; the server keeps running
            import sys
            import traceback
            traceback.print_exc(file=sys.stderr)
            job.state, job.error = 'error', f'{type(exc).__name__}: {exc}'
        finally:
            job.finished = time.time()
            progress.bind(None)
    threading.Thread(target=run, daemon=True, name=f'design-{job.id}').start()
    return job.snapshot()


def make_server(port=8770):
    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Photonic Architecture Explorer local Workspace')
    parser.add_argument('--port', type=int, default=8770)
    parser.add_argument('--open', action='store_true', help='open the default browser')
    args = parser.parse_args(argv)
    from . import parallel
    parallel.enable()   # P11: lens options and field checks in worker processes
    server = make_server(args.port)
    url = f'http://127.0.0.1:{server.server_address[1]}/'
    print(f'Photonic Architecture Explorer {VERSION}: {url}  (Ctrl+C로 종료)', flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
