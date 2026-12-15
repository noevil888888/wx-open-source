import tempfile, unittest, json, csv, contextlib, io
from pathlib import Path
from scanner import Scan, metrics, parse_html, parse_onenote_xml, redact

class ScannerTests(unittest.TestCase):
    def test_counts(self):
        m=metrics('中文 hello world!\n123')
        self.assertEqual(m['han'],2); self.assertEqual(m['english_words'],2); self.assertEqual(m['digits'],3)
    def test_html(self):
        t,r=parse_html('<html><head><title>not body</title></head><body><p>你好</p><div hidden>secret</div><p>hello<img src="x"/></p><script>not visible</script></body></html>')
        self.assertNotIn('secret',t);self.assertNotIn('not body',t);self.assertIn('你好',t);self.assertEqual(len(r),1)
    def test_xml(self):
        t,r=parse_onenote_xml('<one:Page xmlns:one="urn:test"><one:Title><one:T>Title</one:T></one:Title><one:Outline><one:OE><one:T><![CDATA[<span>你好</span>]]></one:T></one:OE><one:OE><one:Image/></one:OE><one:OE><one:InsertedFile preferredName="song.mp3"/></one:OE></one:Outline></one:Page>')
        self.assertEqual(t,'你好');self.assertEqual([a['kind'] for a in r],['image','audio'])
    def test_risk(self):
        fake='AIza'+'X'*35
        self.assertNotIn(fake,redact(fake));self.assertIn('Google API key',metrics(fake)['risks'])
    def test_local_and_cache(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'root';root.mkdir();out=Path(d)/'report';(root/'a.md').write_text('你好 world',encoding='utf-8');(root/'b.md').write_text('你好 world',encoding='utf-8');(root/'photo.png').write_bytes(b'fake');(root/'secret.txt').write_text('AIza'+'X'*35,encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()):
                s=Scan(out);s.local(root,1024*1024);report=s.finish();s=Scan(out);s.local(root,1024*1024);r2=s.finish()
            self.assertEqual(report['local_files'],4);self.assertEqual(report['text_duplicate_groups'],1);self.assertEqual(report['han'],4);self.assertEqual(report['risk_items'],1);self.assertEqual(r2['cached_items'],4)
            self.assertNotIn('AIza'+'X'*35,(out/'inventory.csv').read_text(encoding='utf-8-sig'));self.assertTrue((out/'report.html').is_file())
    def test_partial(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'root';root.mkdir();(root/'long.txt').write_text('abcdef');out=Path(d)/'out'
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                s=Scan(out);s.local(root,1);r=s.finish()
            self.assertEqual(r['status'],'partial');self.assertEqual(r['errors'],1)
if __name__=='__main__':unittest.main()
