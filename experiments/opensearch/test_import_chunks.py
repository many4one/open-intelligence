"""Offline rejection and preservation checks. No Docker, network or packages."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_chunks import read_chunks, sha256
from smoke_test import synthetic_database


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'documents.sqlite3'
        synthetic_database(self.path)

    def read(self):
        return read_chunks(self.path, data_kind='synthetic')

    def test_read_only_preserves_every_vector_and_reference(self):
        before = self.path.read_bytes()
        report, rows = self.read()
        self.assertEqual((report['dimensions'], report['documents'], report['chunks']), (4, 3, 3))
        self.assertEqual(rows[0]['chunk_id'], 'synthetic-alpha')
        self.assertEqual(rows[0]['pages'], [1])
        self.assertEqual(rows[0]['captures'][0]['retrieval_id'], 'capture-synthetic-alpha')
        self.assertEqual(rows[0]['vector'], [1., 0., 0., 0.])
        self.assertEqual(report['source_sha256'], sha256(self.path))
        self.assertEqual(self.path.read_bytes(), before)

    def test_reject_wrong_dimension_missing_or_nonfinite_vectors(self):
        for blob in (b'1234', bytes.fromhex('0000807f') * 4):
            with self.subTest(blob=blob), sqlite3.connect(self.path) as db:
                db.execute('UPDATE embeddings SET vector=? WHERE chunk=1', (blob,))
            with self.assertRaises(ValueError):
                self.read()

    def test_reject_incompatible_profiles(self):
        with sqlite3.connect(self.path) as db:
            profile = json.loads(db.execute('SELECT description FROM embedding_model').fetchone()[0])
            profile['query_prefix'] = 'incompatible'
            db.execute('UPDATE embedding_model SET description=?', (json.dumps(profile),))
        with self.assertRaisesRegex(ValueError, 'profile'):
            self.read()

    def test_reject_private_scope_and_untrusted_sources(self):
        for sql in ("UPDATE partition SET scope='private:" + 'a' * 32 + "'",
                    "UPDATE partition SET scope='public'; UPDATE captures SET provider='private-upload'"):
            with sqlite3.connect(self.path) as db:
                db.executescript(sql)
            with self.assertRaisesRegex(ValueError, 'scope'):
                self.read()

    def test_refuse_unanchored_real_import(self):
        with self.assertRaisesRegex(ValueError, 'anchor'):
            read_chunks(self.path, data_kind='public-baseline')

    def test_reject_missing_capture_and_missing_vector(self):
        with sqlite3.connect(self.path) as db:
            db.execute('DELETE FROM captures WHERE retrieval_id=?', ('capture-synthetic-alpha',))
        with self.assertRaisesRegex(ValueError, 'source references'):
            self.read()
        with sqlite3.connect(self.path) as db:
            db.execute('DELETE FROM embeddings WHERE chunk=1')
        with self.assertRaisesRegex(ValueError, 'vectors'):
            self.read()


if __name__ == '__main__':
    unittest.main()
