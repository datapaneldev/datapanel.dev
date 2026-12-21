"""Heartbeats -> AAMI classes N / S / V / F with a 1-D CNN. Test patients are never seen in training.
Not for clinical use."""
table, splits = load()
wave = binary(table, "signal", (1, 128), "<i2").astype("float32")
wave = (wave - np.median(wave, 2, keepdims=True)) / 200
before, after = (table[c].to_numpy().astype("float32") for c in ("rr_before_s", "rr_after_s"))
record = np.array(table["record"].to_pylist())
median = {r: np.median(before[record == r]) for r in set(record)}
typical = np.array([median[r] for r in record], "float32")
rhythm = np.stack([before / typical, after / typical, typical], 1).clip(0, 3)
x, r = torch.tensor(wave), torch.tensor(rhythm)
y = torch.tensor(table["label"].to_numpy().astype("int64"))


class Beats(nn.Module):
    def __init__(self):
        super().__init__()
        layers, last = [], 1
        for width in (32, 48, 64):
            layers += [nn.Conv1d(last, width, 7, padding=3), nn.BatchNorm1d(width), nn.ReLU(), nn.MaxPool1d(2)]
            last = width
        self.wave = nn.Sequential(*layers, nn.Flatten(), nn.Dropout(0.3), nn.Linear(64 * 16, 64), nn.ReLU())
        self.head = nn.Sequential(nn.Linear(67, 32), nn.ReLU(), nn.Linear(32, 4))

    def forward(self, wave, rhythm):
        return self.head(torch.cat([self.wave(wave), rhythm], 1))


count = np.bincount(y[splits["train"]].numpy(), minlength=4)
weight = torch.tensor((count.sum() / count) ** 0.5, dtype=torch.float32)
net = Beats()
history = fit(net, [x, r], y, splits, nn.CrossEntropyLoss(weight / weight.mean()),
              lambda p, t: macro_f1(p.argmax(1).numpy(), t.numpy(), 4)[0], epochs=8, lr=2e-3)
test = splits["test"]
truth, guess = y[test].numpy(), predict(net, [x, r], test).argmax(1).numpy()
macro, each = macro_f1(guess, truth, 4)
finish("ecg", net, history,
       {"accuracy": (guess == truth).mean(), "macro_f1": macro, "f1_N_S_V_F": each,
        "recall_V": (guess[truth == 2] == 2).mean(), "precision_V": (truth[guess == 2] == 2).mean()},
       {"always_normal_accuracy": (truth == 0).mean(), "always_normal_macro_f1": macro_f1(truth * 0, truth, 4)[0]},
       test_patients=len(set(record[test])))
