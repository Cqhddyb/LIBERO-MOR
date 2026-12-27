"""NumPy audit of action-chunk labels and their *executed prefix* codec.

One trajectory per call; starts are observations immediately BEFORE the
corresponding zero-based command. This scores a codec, not a learned policy.
"""
import numpy as np


def _check(ok, why):
    if not ok:
        raise ValueError(why)


def _array(value, shape):
    x = np.asarray(value)
    _check(x.shape == shape and x.dtype.kind == 'f' and np.isfinite(x).all(), 'shape, dtype or finiteness')
    return x


def normalization_error(raw, observed, mean, std):
    """Independent CPU reference for an additive-epsilon MEAN_STD transform."""
    raw = np.asarray(raw)
    _check(raw.ndim >= 2 and raw.size, 'empty input')
    size = (raw.shape[-1],)
    x = _array(raw, raw.shape).astype(np.float32)
    mu, sigma = (_array(s, size).astype(np.float32) for s in (mean, std))
    _check((sigma > 0).all(), 'nonpositive scale')
    expect = (x - mu) / (sigma + np.float32(1e-8))
    error = float(np.abs(_array(observed, x.shape) - expect).max())
    _check(error <= 1e-5, 'normalization mismatch')
    return error


def check_chunk(commands, starts, *, labels, is_pad, decoded, mean, std, gripper):
    """Check repeat-last labels and prefix after postprocessing, BEFORE clipping.

    Commands are in [-1,1]. `decoded` is [batch,execute,dof]; `labels` is
    [batch,train,dof]. `is_pad` is boolean, True means ignore that time step.
    The gripper channel must have nonzero signed targets. Do not pass predicted
    actions as decoded labels. Count overlapping commands as slots, not trials.
    """
    x, offsets, y = map(np.asarray, (commands, starts, labels))
    _check(x.ndim == 2 and x.size and y.ndim == 3 and y.size, 'empty or missing axes')
    n, dim = x.shape
    b, width, _ = y.shape
    _check(type(gripper) is int and 0 <= gripper < dim, 'gripper index')
    _check(np.abs(_array(x, x.shape)).max() <= 1 and (x[:, gripper] != 0).all(), 'invalid commands')
    _check(offsets.shape == (b,) and offsets.dtype.kind in 'iu' and len(set(offsets.tolist())) == b
           and (offsets >= 0).all() and (offsets < n).all(), 'invalid or duplicate offsets')
    idx = offsets.astype(np.int64)[:, None] + np.arange(width)
    mask = np.asarray(is_pad)
    _check(mask.dtype == np.bool_ and np.array_equal(mask, idx >= n), 'padding mismatch')
    target = x[np.minimum(idx, n-1)]
    err = normalization_error(target, y, mean, std)
    raw = np.asarray(decoded)
    _check(raw.ndim == 3 and 0 < raw.shape[1] <= width, 'invalid execution width')
    k = raw.shape[1]
    valid = ~mask[:, :k]
    actual = _array(raw, (b, k, dim))[valid]
    expected = target[:, :k][valid]
    for result in (actual, np.clip(actual, -1., 1.)):
        _check(np.array_equal(np.sign(result[:, gripper]), np.sign(expected[:, gripper])), 'gripper reversal')
        _check(np.abs(result - expected).max() <= 1e-6, 'decoded action mismatch')
    return dict(windows=b, valid=int((~mask).sum()), padded=int(mask.sum()), executed_slots=len(actual),
                positive=int((actual[:, gripper] > 0).sum()), label_error=err,
                decoded_error=float(np.abs(actual - expected).max()))
