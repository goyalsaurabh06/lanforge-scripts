"""LANforge toolbox decorators for synchronous functions in other Python projects.

Put this toolbox directory on PYTHONPATH, then use the same options as the
corresponding toolbox commands. The decorated function keeps its return value.
"""

import logging
from functools import partial, wraps
from threading import Lock

import lf_l3_l4_suites as suites


__all__ = ["suite", "create", "start", "stop", "monitor", "ToolboxError"]

logger = logging.getLogger(__name__)
# The toolbox temporarily changes process-wide logging and request-worker settings.
_command_lock = Lock()


class ToolboxError(RuntimeError):
    """A toolbox command returned a nonzero exit code. The result is in .result."""

    def __init__(self, command, result):
        self.command = command
        self.result = result
        detail = result.get("error") or "exit code %s" % result["exit"]
        super().__init__("LANforge %s failed (%s)" % (command, detail))


def _run(command, operation):
    with _command_lock:
        result = operation()
    if result["exit"] != 0:
        raise ToolboxError(command, result)
    return result


def _before(command, operation, result_arg):
    def decorate(func):
        @wraps(func)
        def wrapped(*args, **kwargs):
            if result_arg is not None and result_arg in kwargs:
                raise TypeError("%s is provided by the LANforge %s decorator" % (result_arg, command))
            result = _run(command, operation)
            if result_arg is not None:
                kwargs[result_arg] = result
            return func(*args, **kwargs)
        return wrapped
    return decorate


def _endpoint_names(names):
    if isinstance(names, str):
        return (names,)
    return tuple(names)


def suite(names, mgr, *, result_arg=None, **options):
    """Run one or more suites before calling the function. Options match suites.run()."""
    names = _endpoint_names(names)
    return _before("suite", partial(suites.run, names, mgr, **options), result_arg)


def create(mgr, *, result_arg=None, **options):
    """Create traffic endpoints before calling the function. Use proto= and device_list=."""
    return _before("create", partial(suites.toolbox, "create", mgr, **options), result_arg)


def start(mgr, names=(), *, result_arg=None, **options):
    """Start the named endpoints before calling the function. Empty names select all."""
    operation = partial(suites.toolbox, "start", mgr, positional=_endpoint_names(names), **options)
    return _before("start", operation, result_arg)


def stop(mgr, names=(), **options):
    """Stop the named endpoints when the function exits, including on error. Empty names select all."""
    operation = partial(suites.toolbox, "stop", mgr, positional=_endpoint_names(names), **options)

    def decorate(func):
        @wraps(func)
        def wrapped(*args, **kwargs):
            try:
                value = func(*args, **kwargs)
            except BaseException:
                try:
                    _run("stop", operation)
                except Exception:
                    logger.exception("LANforge stop also failed during exception handling")
                raise
            _run("stop", operation)
            return value
        return wrapped
    return decorate


def monitor(mgr, names=(), *, result_arg=None, **options):
    """Sample running endpoints before calling the function. Supply duration= for a timed run."""
    operation = partial(suites.toolbox, "monitor", mgr, positional=_endpoint_names(names), **options)
    return _before("monitor", operation, result_arg)
