"""
sim - the multi-architecture processor simulator package.

Importing this package registers every supported architecture in base's
registry. The web API (api.py) uses base.all_architectures() / base.get().
"""
from . import base              # noqa: F401
from . import riscv             # noqa: F401
from . import teachsim          # noqa: F401
from . import mic1              # noqa: F401
from . import hack              # noqa: F401

from .base import all_architectures, get   # noqa: F401
