import unittest

from edgewright.catalog import ACTIONS, ROLES
from edgewright.solver_catalog import SOLVERS


class SolverCatalogTests(unittest.TestCase):
    def test_covers_all_local_actions_and_role_tools(self):
        self.assertEqual(set(SOLVERS), set(ACTIONS) - {"consult"})
        for role, spec in ROLES.items():
            with self.subTest(role=role):
                self.assertTrue(spec["tools"])
                self.assertFalse(set(spec["tools"]) - SOLVERS.keys())

    def test_each_description_has_three_chinese_fields(self):
        for action, entry in SOLVERS.items():
            with self.subTest(action=action):
                self.assertEqual(set(entry), {"method", "output", "limit"})
                for text in entry.values():
                    self.assertIsInstance(text, str)
                    self.assertRegex(text, r"[\u4e00-\u9fff]")


if __name__ == "__main__":
    unittest.main()
