import unittest

from services.indexing.qdrant_http import stable_point_id


class QdrantIndexingTests(unittest.TestCase):
    def test_point_id_is_stable_for_same_source_and_model(self):
        first = stable_point_id("chunk_001", "BAAI/bge-m3")
        second = stable_point_id("chunk_001", "BAAI/bge-m3")
        self.assertEqual(first, second)

    def test_point_id_changes_with_embedding_model(self):
        text_id = stable_point_id("chunk_001", "BAAI/bge-m3")
        visual_id = stable_point_id("chunk_001", "vidore/colSmol-500M")
        self.assertNotEqual(text_id, visual_id)


if __name__ == "__main__":
    unittest.main()
