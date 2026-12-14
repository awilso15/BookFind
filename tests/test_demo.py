import tempfile, unittest
from pathlib import Path
from backend.api import API
class DemoTest(unittest.TestCase):
    def test_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            api=API(Path(tmp)/'demo.db')
            code,status=api.handle('GET','/api/status'); self.assertEqual(code,200); self.assertEqual(status['books'],12); self.assertEqual(len(status['genres']),6); self.assertFalse(status['authentic_review_data'])
            code,books=api.handle('GET','/api/search',{'q':'haunted house mystery'}); self.assertEqual(code,200); self.assertTrue(books); bid=books[0]['id']
            code,review=api.handle('POST',f'/api/books/{bid}/reviews',body={'rating':1,'review_text':'Terrible and boring.'}); self.assertEqual(code,201); self.assertEqual(review['label'],'negative')
            code,reviews=api.handle('GET',f'/api/books/{bid}/reviews'); self.assertTrue(any(r['review_text']=='Terrible and boring.' for r in reviews))
            self.assertEqual(api.handle('POST',f'/api/library/{bid}',body={'status':'Want to read'})[0],200)
            self.assertEqual(len(api.handle('GET','/api/library')[1]),1)
