import json,threading,urllib.request,urllib.error
from contextlib import contextmanager
import pytest
from backend import legacy_entry as entry

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

@contextmanager
def server(target=8770):
    with entry.ThreadingHTTPServer(('127.0.0.1',0),entry.handler_for(target)) as s:
        worker=threading.Thread(target=s.serve_forever,daemon=True);worker.start()
        try:yield s.server_port
        finally:s.shutdown();worker.join()

def test_page_redirect_retains_path_and_query_and_never_changes_target_host():
    with server() as port:
        with pytest.raises(urllib.error.HTTPError) as exc:urllib.request.build_opener(NoRedirect).open(f'http://127.0.0.1:{port}/?source=bookmark')
        assert exc.value.code==302 and exc.value.headers['Location']=='http://127.0.0.1:8770/?source=bookmark'
        assert exc.value.headers['Cache-Control']=='no-store'

def test_cached_preview_api_calls_and_mutations_are_not_forwarded():
    with server() as port:
        for method in ('GET','POST','PUT','PATCH','DELETE'):
            request=urllib.request.Request(f'http://127.0.0.1:{port}/api/control',data=b'{}' if method!='GET' else None,method=method)
            with pytest.raises(urllib.error.HTTPError) as exc:urllib.request.urlopen(request)
            assert exc.value.code==410 and 'Location' not in exc.value.headers
            assert json.load(exc.value)['canonical_url']=='http://127.0.0.1:8770'

def test_existing_alias_is_reused_without_starting_another_process(monkeypatch,tmp_path):
    with server() as port:
        monkeypatch.setattr(entry,'PORTS',{8770:port})
        monkeypatch.setattr(entry.subprocess,'Popen',lambda *a,**kw:pytest.fail('Existing alias must be reused'))
        result=entry.ensure_legacy_entry(8770,tmp_path);assert result['status']=='already_running'

def test_occupied_other_service_is_preserved(monkeypatch,tmp_path):
    with server(8767) as port:
        monkeypatch.setattr(entry,'PORTS',{8770:port,8767:8773})
        monkeypatch.setattr(entry.subprocess,'Popen',lambda *a,**kw:pytest.fail('Other listener must be preserved'))
        assert entry.ensure_legacy_entry(8770,tmp_path)['status']=='occupied_preserved'

def test_arbitrary_targets_and_absolute_request_paths_are_rejected():
    with pytest.raises(ValueError):entry.handler_for(80)
    with server() as port:
        request=urllib.request.Request(f'http://127.0.0.1:{port}/')
        request.selector='http://example.invalid/'
        with pytest.raises(urllib.error.HTTPError) as exc:urllib.request.urlopen(request)
        assert exc.value.code==400
