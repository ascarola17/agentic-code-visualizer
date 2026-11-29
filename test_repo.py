import unittest,tempfile
from pathlib import Path
from repo_index import index,search
class RepoTests(unittest.TestCase):
    def test_index(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"main.py").write_text("import auth\n")
            (p/"auth.py").write_text("def login(): pass\n")
            result=index(p)
            self.assertIn(("main.py","auth.py"),result["edges"])
            self.assertEqual(search(result,"login")[0]["path"],"auth.py")
if __name__=="__main__": unittest.main()
