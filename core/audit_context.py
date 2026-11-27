from contextvars import ContextVar


_current_actor = ContextVar("eam_audit_actor", default=None)


def current_actor():
    return _current_actor.get()


def set_actor(actor):
    return _current_actor.set(actor)


def reset_actor(token):
    _current_actor.reset(token)
