"""Every default-pattern test module must belong to a declared runner layer."""

from pathlib import Path
import unittest

import run_tests


class TestTestDiscovery(unittest.TestCase):
    def test_no_test_modules_outside_declared_layers(self) -> None:
        root = Path(run_tests.__file__).resolve().parent
        layer_directories = [root / directory for directory in run_tests.LAYER_DIRS.values()]
        orphaned = sorted(
            module.relative_to(root).as_posix()
            for module in (root / "tests").rglob(run_tests.DEFAULT_PATTERN)
            if module.is_file()
            and not any(directory in module.parents for directory in layer_directories)
        )
        self.assertEqual(
            orphaned,
            [],
            f"Test modules matching {run_tests.DEFAULT_PATTERN!r} outside LAYER_DIRS:\n"
            + "\n".join(orphaned),
        )


if __name__ == "__main__":
    unittest.main()
