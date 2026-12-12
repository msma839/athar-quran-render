import json, subprocess, numpy as np, sys

def feats(path, sr=16000, hop=0.1, nfft=512, nmel=24):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr),
                          '-f', 's16le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    h = int(sr * hop)
    n = len(x) // h
    frames = np.lib.stride_tricks.sliding_window_view(x[:n * h], h)[::h]
    win = np.hanning(h).astype(np.float32)
    S = np.abs(np.fft.rfft(frames * win, nfft)) ** 2
    edges = np.linspace(0, S.shape[1], nmel + 1).astype(int)
    M = np.stack([S[:, edges[i]:max(edges[i] + 1, edges[i + 1])].mean(1) for i in range(nmel)], 1)
    M = np.log1p(M * 1e6)
    M = (M - M.mean(0)) / (M.std(0) + 1e-6)
    return M.astype(np.float32)

def dtw(A, B):
    n, m = len(A), len(B)
    D = np.full((n, m), np.inf, dtype=np.float32)
    D[0, 0] = ((A[0] - B[0]) ** 2).sum()
    for i in range(1, n):
        d = ((B - A[i]) ** 2).sum(1)
        prev = D[i - 1]
        u = d + np.minimum(prev, np.concatenate(([np.inf], prev[:-1])))
        cs = np.cumsum(d)
        D[i] = cs + np.minimum.accumulate(u - cs)
    i, j = n - 1, m - 1
    path = [(i, j)]
    while i > 0 or j > 0:
        opts = []
        if i > 0:
            opts.append((D[i - 1, j], i - 1, j))
        if i > 0 and j > 0:
            opts.append((D[i - 1, j - 1], i - 1, j - 1))
        if j > 0:
            opts.append((D[i, j - 1], i, j - 1))
        _, i, j = min(opts)
        path.append((i, j))
    return path[::-1]

if __name__ == '__main__':
    aaqib, ref, boundsfile, out = sys.argv[1:5]
    A = feats(aaqib)
    B = feats(ref)
    print('frames', len(A), len(B), flush=True)
    path = dtw(A, B)
    print('path', len(path), flush=True)
    mapr = {}
    for i, j in path:
        mapr[i] = j
    b = json.load(open(boundsfile))['bounds']
    hop = 0.1
    res, last = [], 0
    for s in b[1:-1]:
        tgt = s / hop
        i = last
        while i < len(A) and mapr.get(i, 0) < tgt:
            i += 1
        res.append(round(i * hop, 2))
        last = i
    print('mapped cuts', res, flush=True)
    json.dump(res, open(out, 'w'))
