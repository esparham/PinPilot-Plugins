"""Run all plugin suites, or pass one package folder name."""
import argparse
import unittest

from tests.support import HOST, ROOT, test_environment


def plugin_suites():
    for source_root, test_root in ((ROOT / "plugins", ROOT / "plugins"),
                                   (HOST / "backend/plugins", ROOT / "bundled")):
        for group in ("data_sources", "hardware", "hardware_interfaces"):
            for manifest in sorted((source_root / group).glob("*/plugin.json")):
                name = manifest.parent.name
                yield name, test_root / group / name / "tests"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin", nargs="?")
    args = parser.parse_args()
    with test_environment():
        selected = [(name, directory) for name, directory in plugin_suites()
                    if args.plugin is None or name == args.plugin]
        if not selected or (args.plugin and len(selected) != 1):
            parser.error("Pass a unique plugin package folder name.")
        all_tests = unittest.TestSuite()
        for name, directory in selected:
            modules = [".".join(file.relative_to(ROOT).with_suffix("").parts)
                       for file in sorted(directory.rglob("test_*.py"))]
            suite = unittest.TestLoader().loadTestsFromNames(modules)
            if not suite.countTestCases():
                parser.error(f"No test cases found for {name} in {directory}.")
            all_tests.addTests(suite)
        return not unittest.TextTestRunner(verbosity=2).run(all_tests).wasSuccessful()


if __name__ == "__main__":
    raise SystemExit(main())
