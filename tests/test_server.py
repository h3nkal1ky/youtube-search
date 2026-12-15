import json
import threading
import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from ytsearch.app import Handler, SearchState
from ytsearch import app
from ytsearch.ranking import Video


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_state=app.STATE
        app.STATE=SearchState()
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close()
        cls.thread.join(timeout=2)
        app.STATE=cls.original_state

    def test_static_and_status(self):
        with urlopen(self.base) as r:
            html=r.read().decode('utf-8');self.assertIn('Скачать links.txt',html)
            self.assertNotIn('vidIQ',html.split('<body>')[0])
            self.assertNotIn('CSV',html)
            self.assertNotIn('Формат экспорта',html)
            self.assertNotIn('<th>Канал</th>',html)
            self.assertNotIn('<th>Ссылка</th>',html)
            self.assertIn('<th>Просмотры</th>',html)
            self.assertIn('LITE · VERSION 3.1',html)
        with urlopen(self.base+'/api/status') as r:
            data=json.load(r);self.assertIn(data['status'], {'idle', 'done'})
            self.assertNotIn('seo_checked',data)

    def test_txt_export(self):
        with app.STATE.lock:
            app.STATE.results=[Video(1,'abcdefghijk','Example'),Video(2,'abcdefghijl','Second')]
        with urlopen(self.base+'/api/export/links.txt') as r:
            self.assertIn('filename="links.txt"', r.headers['Content-Disposition'])
            self.assertTrue(r.headers['Content-Type'].startswith('text/plain'))
            payload=r.read().decode()
            self.assertEqual(payload,'https://www.youtube.com/watch?v=abcdefghijk\nhttps://www.youtube.com/watch?v=abcdefghijl\n')
        with self.assertRaises(HTTPError) as cm:
            urlopen(self.base+'/api/export?kind=videos')
        self.assertEqual(cm.exception.code,404)

    def test_cross_origin_protection(self):
        req=Request(self.base+'/api/search',data=b'{}',method='POST',headers={'Origin':'http://bad.example','Content-Type':'application/json'})
        with self.assertRaises(HTTPError) as cm:urlopen(req)
        self.assertEqual(cm.exception.code,403)

    def test_invalid_search(self):
        req=Request(self.base+'/api/search',data=b'{"topic":""}',method='POST',headers={'Content-Type':'application/json'})
        with self.assertRaises(HTTPError) as cm:urlopen(req)
        self.assertEqual(cm.exception.code,400)

    def test_state_search_mock(self):
        old=app.scrape
        def fake_scrape(**kwargs):
            videos=[Video(1,'abcdefghijk','First'),Video(3,'abcdefghijl','Second')]
            kwargs['on_progress']('search',2,100,videos,'Two links')
            return videos,['Mock warning'],3
        app.scrape=fake_scrape
        try:
            app.STATE.results=[]
            app.STATE.start(topic='python',count=100)
            import time
            for i in range(80):
                if app.STATE.snapshot()['status']=='done':break
                time.sleep(.01)
            snapshot=app.STATE.snapshot()
            self.assertEqual(snapshot['status'],'done')
            self.assertEqual([v['search_rank'] for v in snapshot['results']],[1,3])
            self.assertEqual(snapshot['raw_count'],3)
        finally:
            app.scrape=old

if __name__=='__main__': unittest.main()
