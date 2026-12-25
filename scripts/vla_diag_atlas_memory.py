"""Read-only, content-addressed notes. Only the note text is sent to a policy.

For trusted hosts: callers must derive the evidence IDs and text from verified attempts.
A read binds a particular note to an inference request; this does not prove causal use.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re


def digest(record):
    return sha256(json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def valid(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}',value)


@dataclass(frozen=True)
class Note:
    text: str
    sources: tuple[str,...]

    def __post_init__(self):
        if not (type(self.text) is str and 0<len(self.text)<=8192 and type(self.sources) is tuple and
                self.sources and all(valid(s) for s in self.sources) and len(set(self.sources))==len(self.sources)):
            raise ValueError('Require nonempty text and unique evidence IDs')

    def manifest(self):
        return dict(kind='atlas-note-v1',text_sha256=sha256(self.text.encode()).hexdigest(),sources=list(self.sources))

    @property
    def pin(self):
        return digest(self.manifest())

    def read(self,expected):
        if expected!=self.pin:
            raise ValueError('Changed or unauthorized practice memory')
        return self.text

    def receipt(self,expected,prompt,query):
        text=self.read(expected)
        if not valid(query) or prompt.count(text)!=1:
            raise ValueError('Practice memory not bound to exactly one prompt span')
        return dict(note=self.pin,prompt_sha256=sha256(prompt.encode()).hexdigest(),query=query)
