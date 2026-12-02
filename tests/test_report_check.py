"""Regression checks use synthetic reports only."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts.report_check import ROUTES, inventory, main, review


class DeliveryChecks(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_each_route_inventories_exact_source_and_skips_office_lock(self):
        source = self.root / "材料.txt"
        source.write_bytes(b"example")
        (self.root / "~$draft.docx").write_bytes(b"ignore")
        for route in ROUTES:
            result = inventory(self.root, route)
            self.assertEqual(result["route"], route)
            self.assertEqual(result["files"], [{"path": source.name, "bytes": 7,
                "sha256": hashlib.sha256(b"example").hexdigest()}])

    def test_final_docx_split_runs_and_footer(self):
        path = self.root / "example.docx"
        xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>{}</w:t></w:r><w:r><w:t>{}</w:t></w:r></w:p></w:document>'
        with ZipFile(path, "w") as doc:
            doc.writestr("word/document.xml", xml.format("待", "补充"))
            doc.writestr("word/footer1.xml", xml.format("仅供", "参考"))
        matches = review(path)["review_matches"]
        self.assertEqual([hit["match"] for hit in matches], ["待补充", "仅供参考"])

    def test_material_conditions_survive_and_unreadable_files_fail(self):
        file = self.root / "结论.txt"
        file.write_text("按50%实现概率折价。续约率低于60%时暂停扩张。", encoding="utf-8")
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(main(["prose", str(file)]), 0)
            file.write_text("建议后续核实。", encoding="utf-8")
            self.assertEqual(main(["prose", str(file)]), 1)
            file.write_text("", encoding="utf-8")
            self.assertEqual(main(["prose", str(file)]), 2)
            self.assertEqual(main(["prose", str(self.root / "missing.pdf")]), 2)
