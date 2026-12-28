"""Build step for the wheel; everything declarative is in pyproject.toml.

Some repository files are read at run time (the What's new entries, the help tutorials, the recorded demo replay).
They live outside `src/`, so they are copied into `openbridge/_bundled/` while the wheel is built instead of being
committed twice. An editable install reads them from the checkout and needs no copy.
"""
import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

ROOT = Path(__file__).resolve().parent
BUNDLED = ('README.md', 'README.fr.md', 'docs/INSTALL_FACTS.json', 'docs/TROUBLESHOOTING.md', 'docs/TROUBLESHOOTING.fr.md',
           'docs/tutorials/*.md', 'docs/evidence/demo-replay-s5-s5b.json')


class BuildPy(build_py):
    def _bundle(self):
        for pattern in BUNDLED:
            found = sorted(ROOT.glob(pattern))
            if not found:
                raise FileNotFoundError('needed at run time but missing from the source tree: ' + pattern)
            for path in found:
                yield path, Path(self.build_lib) / 'openbridge' / '_bundled' / path.relative_to(ROOT)

    def run(self):
        super().run()
        if not getattr(self, 'editable_mode', False):
            for source, target in self._bundle():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)

    def get_outputs(self, include_bytecode=1):
        outputs = super().get_outputs(include_bytecode)
        if getattr(self, 'editable_mode', False):
            return outputs
        return outputs + [str(target) for _, target in self._bundle()]


setup(cmdclass={'build_py': BuildPy})
