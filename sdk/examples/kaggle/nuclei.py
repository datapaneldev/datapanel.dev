"""Find cell nuclei in microscope images with a small U-Net. Baseline: Otsu threshold."""
table, splits = load()
image = binary(table, "image", (128, 128, 3)).astype("float32") / 255
grey = image.mean(3)
flip = grey.mean((1, 2)) > 0.5  # stained tissue is dark on light: make nuclei bright everywhere
grey[flip] = 1 - grey[flip]
low, high = grey.min((1, 2), keepdims=True), np.quantile(grey, 0.995, (1, 2), keepdims=True)
grey = ((grey - low) / (high - low + 1e-3)).clip(0, 1)
x = torch.tensor(np.concatenate([grey[:, None], image.transpose(0, 3, 1, 2)], 1).astype("float32"))
y = torch.tensor(binary(table, "mask", (128, 128)).astype("float32"))


def double(i, o):
    return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(),
                         nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU())


class UNet(nn.Module):
    def __init__(self, a=8, b=16, c=32):
        super().__init__()
        self.d1, self.d2, self.mid = double(4, a), double(a, b), double(b, c)
        self.up2, self.u2 = nn.ConvTranspose2d(c, b, 2, 2), double(2 * b, b)
        self.up1, self.u1 = nn.ConvTranspose2d(b, a, 2, 2), double(2 * a, a)
        self.out = nn.Conv2d(a, 1, 1)

    def forward(self, x):
        one = self.d1(x)
        two = self.d2(nn.functional.max_pool2d(one, 2))
        z = self.mid(nn.functional.max_pool2d(two, 2))
        z = self.u2(torch.cat([self.up2(z), two], 1))
        return self.out(self.u1(torch.cat([self.up1(z), one], 1)))[:, 0]


def dice(mask, truth):
    """Mean over images, so large nuclei do not dominate."""
    both = (mask * truth).sum((1, 2))
    return ((2 * both + 1) / (mask.sum((1, 2)) + truth.sum((1, 2)) + 1)).mean()


def loss(p, t):
    return nn.functional.binary_cross_entropy_with_logits(p, t) + 1 - dice(p.sigmoid(), t)


def flips(values, wanted):
    k, mirror = int(torch.randint(4, ())), torch.rand(()) < 0.5
    move = lambda z: torch.rot90(z.flip(-1) if mirror else z, k, (-2, -1))
    return [move(values[0])], move(wanted)


def otsu(g):
    h = np.histogram(g, 64, (0, 1))[0] / g.size
    centre, w = (np.arange(64) + 0.5) / 64, np.cumsum(h)
    m = np.cumsum(h * centre)
    return g > (np.argmax((m[-1] * w - m) ** 2 / (w * (1 - w) + 1e-9)) + 1) / 64


net = UNet()
history = fit(net, [x], y, splits, loss, lambda p, t: dice((p > 0).float(), t), epochs=18, batch=16,
              lr=8e-3, augment=flips, budget=200)
test = splits["test"]
base = torch.tensor(np.stack([otsu(g) for g in grey[test]]).astype("float32"))
finish("nuclei", net, history, {"dice": dice((predict(net, [x], test, 32) > 0).float(), y[test])},
       {"otsu_threshold_dice": dice(base, y[test])})
