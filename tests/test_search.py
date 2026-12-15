import unittest
from ytsearch.browser_search import collect_cards, url_video_id
from ytsearch.ranking import Video, is_excluded, links_txt


class SearchTests(unittest.TestCase):
    def test_url_ids(self):
        self.assertEqual(url_video_id('https://www.youtube.com/watch?v=cn46gA2PUVQ&utm_source=chatgpt.com'), 'cn46gA2PUVQ')
        self.assertEqual(url_video_id('https://youtu.be/cn46gA2PUVQ?t=3'), 'cn46gA2PUVQ')
        self.assertIsNone(url_video_id('https://example.com/watch?v=cn46gA2PUVQ'))
        self.assertIsNone(url_video_id('https://www.youtube.com/playlist?list=abc'))

    def test_cyrillic_filter(self):
        self.assertTrue(is_excluded(Video(1, 'abcdefghijk', 'Хорошая игра')))
        self.assertTrue(is_excluded(Video(1, 'abcdefghijk', 'Good game', 'Русский канал')))
        self.assertFalse(is_excluded(Video(1, 'abcdefghijk', 'Good game', 'Nice channel')))
        self.assertFalse(is_excluded(Video(1, 'abcdefghijk', 'Хорошая игра'), exclude_cyrillic=False))

    def test_collect_preserves_original_rank(self):
        cards = [
            {'url':'https://www.youtube.com/watch?v=abcdefghijk','title':'First'},
            {'url':'https://www.youtube.com/watch?v=12345678901','title':'Привет'},
            {'url':'https://www.youtube.com/watch?v=abcdefghijl','title':'Third'},
            {'url':'https://www.youtube.com/watch?v=abcdefghijk','title':'Dupe'},
            {'url':'https://evil.invalid/watch?v=abcdefghijm','title':'Bad'},
            {'url':'https://www.youtube.com/watch?v=abcdefghijm','title':'Fourth'},
        ]
        seen, items = set(), []
        added, rejected = collect_cards(cards, seen=seen, selected=items, exclude_cyrillic=True, limit=100)
        self.assertEqual((added,rejected), (4,1))
        self.assertEqual([v.search_rank for v in items], [1,3,4])
        self.assertEqual([v.selected_rank for v in items], [1,2,3])
        self.assertEqual(len(seen), 4)
        self.assertEqual(links_txt(items).decode(), 'https://www.youtube.com/watch?v=abcdefghijk\nhttps://www.youtube.com/watch?v=abcdefghijl\nhttps://www.youtube.com/watch?v=abcdefghijm\n')

    def test_pagination_dedup_and_limit(self):
        seen, items = set(), []
        for k in range(5):
            cards=[{'url':'https://youtube.com/watch?v='+f'{i:011d}', 'title':f'Video {i}'} for i in range(k*30)]
            collect_cards(cards,seen=seen,selected=items,exclude_cyrillic=False,limit=100)
            if len(items)==100:break
        self.assertEqual(len(items), 100)
        self.assertEqual(len(set(v.video_id for v in items)),100)
        self.assertEqual([v.search_rank for v in items],list(range(1,101)))

    def test_empty_txt(self):
        self.assertEqual(links_txt([]), b'')

    def test_utf8_txt_only_links(self):
        v=Video(1,'abcdefghijk','Шутер')
        self.assertEqual(links_txt([v]),b'https://www.youtube.com/watch?v=abcdefghijk\n')

if __name__ == '__main__': unittest.main()
