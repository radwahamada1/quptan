import numpy as np


def blur(a, sigma):
    r = max(1, int(sigma * 3))
    x = np.arange(-r, r + 1)
    k = np.exp(-x ** 2 / (2 * sigma ** 2))
    k /= k.sum()

    def conv(arr, axis):
        arr = np.moveaxis(arr, axis, -1)
        p = np.pad(arr, [(0, 0)] * (arr.ndim - 1) + [(r, r)], mode='edge')
        out = np.zeros_like(arr)
        for i, w in enumerate(k):
            out += w * p[..., i:i + arr.shape[-1]]
        return np.moveaxis(out, -1, axis)
    return conv(conv(a, 0), 1)
