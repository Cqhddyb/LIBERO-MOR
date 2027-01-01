"""Audit the output of a pinned OpenPI FAST decoder without re-querying it.

One observer per single-threaded trusted worker. This is an interface diagnostic,
not a judge or a reason to drop a trial. Never log generated text or action tokens.
"""
from __future__ import annotations

from contextlib import redirect_stdout
import hashlib
from unittest.mock import patch

import numpy as np


SHAPE = (10, 7)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def block(raw):
    check(isinstance(raw, np.ndarray) and raw.shape == SHAPE and raw.dtype.kind == 'f'
          and np.isfinite(raw).all(), 'invalid action block')
    return raw


def digest(x):
    return hashlib.sha256(x.astype('<f4', copy=False).tobytes(order='C')).hexdigest()


class _Messages:
    """The pinned processor prints the full input tokens on exceptions. Drop those."""
    warning = False

    def write(self, text):
        if text.startswith('Error decoding tokens:'):
            self.warning = True
        return len(text)

    def flush(self):
        pass


class ObservedDecoder:
    """Wrap only the output tokenizer. Never synthesize or replace an action.

    Bind this object to ExtractFASTActions.tokenizer, not the input tokenizer.
    After each native inference call finish() exactly once with the *post*-
    transform 10x7 actions. Any exception poisons this instance. The caller is
    responsible for durable one-use authorization before invoking the model.
    """
    def __init__(self, original):
        check(__debug__, 'FAST coefficient validation requires assertions')
        self.original = original
        self._pending = None

    def extract_actions(self, tokens, action_horizon, action_dim):
        previous, self._pending = self._pending, False
        check(previous is None, 'unconsumed or failed decode')
        check((action_horizon, action_dim) == SHAPE, 'unexpected output shape')
        pg = self.original._paligemma_tokenizer
        bpe = self.original._fast_tokenizer.bpe_tokenizer
        read, expand = pg.decode, bpe.decode
        headers, sizes = [], []
        messages = _Messages()

        def inspect_header(*args, **kw):
            text = read(*args, **kw)
            headers.append('Action: ' in text)
            return text

        def inspect_size(*args, **kw):
            try:
                chars = expand(*args, **kw)
                sizes.append(len(chars))
                return chars
            except Exception:
                sizes.append(None)
                raise  # The pinned processor, not this monitor, owns its recovery behavior.

        with patch.object(pg, 'decode', inspect_header), patch.object(bpe, 'decode', inspect_size), \
                redirect_stdout(messages):
            result = self.original.extract_actions(tokens, action_horizon, action_dim)
        block(result)
        check(len(headers) == 1 and len(sizes) == int(headers[0]), 'unexpected decoder call count')
        if not headers[0]:
            status = 'missing_header'
        elif sizes == [None]:
            status = 'bpe_exception'
        elif sizes != [70]:
            status = 'coefficient_count'
        else:
            status = 'decoded'
        check(messages.warning == (status in ('bpe_exception', 'coefficient_count')),
              'decoder warning disagrees with observed branch')
        zero = not np.any(result)
        check(status == 'decoded' or zero, 'fallback behavior changed')
        self._pending = dict(status=status, coefficients=sizes[0] if sizes else None,
                             normalized_zero=zero, normalized_sha256=digest(result))
        return result

    def finish(self, actions):
        """Match the original float32 conversion, then clip each channel once."""
        event, self._pending = self._pending, False
        check(type(event) is dict, 'missing or already consumed decode')
        with np.errstate(over='ignore'):
            raw = block(block(actions).astype(np.float32, order='C', copy=True))
        sent = np.clip(raw, -1., 1.)
        clipped = raw != sent
        check(np.array_equal(np.signbit(raw[:, 6]), np.signbit(sent[:, 6])), 'gripper sign')
        event.update(native_sha256=digest(raw), sent_sha256=digest(sent),
                     ticks_clipped=int(clipped.any(axis=1).sum()),
                     channels_clipped=clipped.sum(axis=0).tolist(),
                     nonzero_ticks=int((sent != 0).any(axis=1).sum()),
                     nonzero_grip_ticks=int(np.count_nonzero(sent[:, 6])))
        self._pending = None
        return sent, event
