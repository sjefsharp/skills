import importlib.util
import unittest
from pathlib import Path


def load_module(name):
    path = Path(__file__).with_name(name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = load_module("check_code_comments")
hook = load_module("software_factory_source_policy_hook")


class SourcePolicyTests(unittest.TestCase):
    def test_python_comment_and_docstring_are_detected(self):
        source = b'"""Explanation."""\nvalue = 1  # instruction\n'
        self.assertEqual({kind for kind, _, _ in checker.source_comments("source.py", source)}, {"comment", "docstring"})

    def test_strings_and_shebang_are_preserved(self):
        source = b'#!/usr/bin/env python3\nvalue = "# not a comment"\n'
        self.assertEqual(checker.source_comments("source.py", source), [])

    def test_existing_comment_is_not_a_new_comment(self):
        before = b'value = 1  # existing\n'
        after = b'value = 2  # existing\n'
        self.assertEqual(checker.additions("source.py", before, after), [])
        self.assertTrue(checker.additions("source.py", before, after + b'# new\n'))

    def test_javascript_documentation_comment_is_detected(self):
        self.assertTrue(checker.source_comments("source.mjs", b'/** explanation */\nexport const x = 1;\n'))

    def test_work_item_names_are_rejected(self):
        for name in ("test_regression_127", "fix_pr_148", "test_123"):
            self.assertTrue(checker.transient_name(name))
        self.assertFalse(checker.transient_name("test_adr_001_boundary"))

    def test_compound_and_code_execution_are_blocked(self):
        for tool, command in (("terminal", "cd repo && git commit -m change"),
                              ("execute_code", "git commit -m change")):
            with self.assertRaises(ValueError):
                hook.inspect({"tool_name": tool, "tool_input": {"command": command}})

    def test_read_only_commands_are_allowed(self):
        hook.inspect({"tool_name": "terminal", "tool_input": {"command": "git status --short"}})


if __name__ == "__main__":
    unittest.main()
