"""Minimal fake SDK clients that record kwargs and return canned responses."""
from types import SimpleNamespace


class Obj(SimpleNamespace):
    """Attribute bag that also offers the SDK serialisers adapters call."""

    def model_dump(self, **_):
        return {k: (v.model_dump() if isinstance(v, Obj) else v) for k, v in vars(self).items()}

    to_dict = model_dump


class Recorder:
    def __init__(self, response):
        self.calls = []
        self.response = response

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def anthropic_client(response, parsed=None):
    plain, beta = Recorder(response), Recorder(response)
    parse = Recorder(Obj(parsed_output=parsed))
    client = SimpleNamespace(
        messages=SimpleNamespace(create=plain, parse=parse),
        beta=SimpleNamespace(messages=SimpleNamespace(create=beta)),
    )
    return client, plain, beta, parse


def anthropic_response(content, stop_reason="end_turn", **usage):
    u = {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    u.update(usage)
    return Obj(content=content, stop_reason=stop_reason, usage=Obj(**u), model="claude-opus-5-5")
