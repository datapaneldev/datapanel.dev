"""Lid-driven cavity flow: (lid velocity profile, Reynolds number) -> steady velocity field with a small
Fourier Neural Operator. The network outputs a stream function, so the flow is divergence-free."""
table, splits = load()
fields = {k: binary(table, k, shape, "<f4") for k, shape in (("lid", (48,)), ("u", (48, 48)), ("v", (48, 48)))}
n, size = table.num_rows, 48
step = 1 / (size + 1)
target = torch.tensor(np.stack([fields["u"], fields["v"]], 1))
rows, test = splits["train"], splits["test"]
log_re = np.log(table["re"].to_numpy())
log_re = (log_re - log_re[rows].mean()) / log_re[rows].std()
grid = np.arange(1, size + 1) * step
wide = lambda a: np.broadcast_to(a, (n, size, size))
x = torch.tensor(np.stack([wide(fields["lid"][:, :, None]), wide(log_re[:, None, None]), wide(grid[:, None]), wide(grid)],
                          1).astype("float32"))
edge = torch.tensor(16 * np.outer(grid * (1 - grid), grid * (1 - grid)), dtype=torch.float32)


class Spectral(nn.Module):
    def __init__(self, width, modes):
        super().__init__()
        self.modes = modes
        self.weight = nn.Parameter(torch.randn(2, width, width, modes, modes, 2) / width**2)

    def forward(self, z):
        f, m = torch.fft.rfft2(z), self.modes
        out, w = torch.zeros_like(f), torch.view_as_complex(self.weight)
        out[:, :, :m, :m] = torch.einsum("bixy,ioxy->boxy", f[:, :, :m, :m], w[0])
        out[:, :, -m:, :m] = torch.einsum("bixy,ioxy->boxy", f[:, :, -m:, :m], w[1])
        return torch.fft.irfft2(out, s=z.shape[-2:])


class FNO(nn.Module):
    def __init__(self, width=20, modes=8, layers=3):
        super().__init__()
        self.enter = nn.Conv2d(4, width, 1)
        self.spectral = nn.ModuleList(Spectral(width, modes) for _ in range(layers))
        self.local = nn.ModuleList(nn.Conv2d(width, width, 1) for _ in range(layers))
        self.leave = nn.Sequential(nn.Conv2d(width, 48, 1), nn.GELU(), nn.Conv2d(48, 1, 1))

    def forward(self, x):
        z = self.enter(x)
        for spectral, local in zip(self.spectral, self.local):
            z = z + nn.functional.gelu(spectral(z) + local(z))
        psi = nn.functional.pad(self.leave(z)[:, 0] * edge * 0.2, (1, 1, 1, 1))  # zero on every wall
        return torch.stack([(psi[:, 1:-1, 2:] - psi[:, 1:-1, :-2]), (psi[:, :-2, 1:-1] - psi[:, 2:, 1:-1])], 1) / (2 * step)


def relative_l2(p, t):
    return ((p - t).flatten(1).norm(dim=1) / t.flatten(1).norm(dim=1)).mean()


net = FNO()
history = fit(net, [x], target, splits, relative_l2, lambda p, t: -relative_l2(p, t), epochs=150, batch=16, lr=5e-3, decay=1e-5)
terms = np.column_stack([np.ones(n), log_re, table["a1"].to_numpy(), table["a2"].to_numpy()])
terms = np.column_stack([terms, terms[:, 1:] ** 2, terms[:, 1:2] * terms[:, 2:]])
flat = target.numpy().reshape(n, -1)
fitted = torch.tensor(terms[test] @ np.linalg.lstsq(terms[rows], flat[rows], rcond=None)[0]).float()
finish("fluid", net, history, {"relative_l2": relative_l2(predict(net, [x], test), target[test])},
       {"quadratic_regression": relative_l2(fitted, target[test].flatten(1)),
        "mean_field": relative_l2(target[rows].mean(0, keepdim=True).expand_as(target[test]), target[test])})
